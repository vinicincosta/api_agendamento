from datetime import timedelta

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

import config
from auth import roles_required
from models import Cliente, Consulta, session_local
from services.agenda import STATUS_VALIDOS, travar_medico, validar_horario
from services.validacao import ErroApi, corpo_json, data_hora, inteiro, texto

bp = Blueprint("consultas", __name__)

TODOS = ("admin", "secretaria", "medico")


def medico_do_pedido(valor):
    """Médico só opera na própria agenda, mesmo que mande outro id no JSON."""
    if g.usuario["papel"] == "medico":
        proprio = g.usuario["medico_id"]
        if valor is not None and inteiro(valor, "medico_id") != proprio:
            raise ErroApi("Médico só pode acessar a própria agenda", 403)
        return proprio
    return inteiro(valor, "medico_id")


def buscar_consulta(db_session, id_consulta):
    consulta = db_session.get(Consulta, id_consulta)
    # 404 também para consulta de outro médico, para não revelar que existe
    if not consulta or (g.usuario["papel"] == "medico" and consulta.medico_id != g.usuario["medico_id"]):
        raise ErroApi("Consulta não encontrada", 404)
    return consulta


@bp.route("/consultas", methods=["GET"])
@roles_required(*TODOS)
def listar_consultas():
    """Filtros opcionais: ?medico_id=1&de=2026-12-07T00:00&ate=2026-12-12T00:00"""
    db_session = session_local()
    try:
        sql = select(Consulta).order_by(Consulta.inicio)

        filtro = request.args.get("medico_id")
        if g.usuario["papel"] == "medico" or filtro:
            sql = sql.where(Consulta.medico_id == medico_do_pedido(filtro))
        if request.args.get("de"):
            sql = sql.where(Consulta.inicio >= data_hora(request.args["de"], "de"))
        if request.args.get("ate"):
            sql = sql.where(Consulta.inicio < data_hora(request.args["ate"], "ate"))

        consultas = db_session.execute(sql.limit(500)).scalars()
        return jsonify({"lista_consultas": [c.serialize_consulta() for c in consultas]}), 200
    finally:
        db_session.close()


@bp.route("/consultas/<int:id_consulta>", methods=["GET"])
@roles_required(*TODOS)
def get_consulta(id_consulta):
    db_session = session_local()
    try:
        return jsonify(buscar_consulta(db_session, id_consulta).serialize_consulta()), 200
    finally:
        db_session.close()


@bp.route("/consultas", methods=["POST"])
@roles_required(*TODOS)
def criar_consulta():
    db_session = session_local()
    try:
        dados = corpo_json()
        medico_id = medico_do_pedido(dados.get("medico_id"))
        cliente_id = inteiro(dados.get("cliente_id"), "cliente_id")
        inicio = data_hora(dados.get("inicio"), "inicio")
        if dados.get("fim"):
            fim = data_hora(dados["fim"], "fim")
        else:
            fim = inicio + timedelta(minutes=config.DURACAO_PADRAO_MIN)
        observacao = texto(dados, "observacao", 500, obrigatorio=False)

        # A trava vale até o commit: checagem e gravação na mesma transação
        travar_medico(db_session, medico_id)
        if not db_session.get(Cliente, cliente_id):
            raise ErroApi("Cliente não encontrado", 404)
        validar_horario(db_session, medico_id, inicio, fim)

        consulta = Consulta(medico_id=medico_id, cliente_id=cliente_id, inicio=inicio,
                            fim=fim, status="agendada", observacao=observacao)
        consulta.save(db_session)
        return jsonify(consulta.serialize_consulta()), 201
    except Exception:
        db_session.rollback()
        raise
    finally:
        db_session.close()


@bp.route("/consultas/<int:id_consulta>", methods=["PUT"])
@roles_required(*TODOS)
def editar_consulta(id_consulta):
    """
    Envie só o que mudar. Para cancelar: {"status": "cancelada"}.
    Ao mudar apenas o início, a duração atual é mantida.
    """
    db_session = session_local()
    try:
        dados = corpo_json()
        consulta = buscar_consulta(db_session, id_consulta)

        medico_original = consulta.medico_id
        medico_id = medico_original
        if "medico_id" in dados:
            medico_id = medico_do_pedido(dados["medico_id"])
        status = dados.get("status", consulta.status)
        if status not in STATUS_VALIDOS:
            raise ErroApi("Status inválido: " + ", ".join(STATUS_VALIDOS))

        # Trava e relê a consulta, que pode ter mudado enquanto esperava a vez
        if status != "cancelada":
            travar_medico(db_session, medico_id)
        db_session.refresh(consulta, with_for_update=True)
        if consulta.medico_id != medico_original:
            raise ErroApi("A consulta foi alterada por outra pessoa. Recarregue.", 409)

        inicio, fim = consulta.inicio, consulta.fim
        if "inicio" in dados:
            duracao = fim - inicio
            inicio = data_hora(dados["inicio"], "inicio")
            fim = inicio + duracao
        if "fim" in dados:
            fim = data_hora(dados["fim"], "fim")

        mudou_horario = (inicio, fim, medico_id) != (consulta.inicio, consulta.fim, consulta.medico_id)
        reativou = consulta.status == "cancelada" and status != "cancelada"
        if status != "cancelada" and (mudou_horario or reativou):
            validar_horario(db_session, medico_id, inicio, fim, ignorar_id=id_consulta)

        if "cliente_id" in dados:
            cliente_id = inteiro(dados["cliente_id"], "cliente_id")
            if not db_session.get(Cliente, cliente_id):
                raise ErroApi("Cliente não encontrado", 404)
            consulta.cliente_id = cliente_id
        if "observacao" in dados:
            consulta.observacao = texto(dados, "observacao", 500, obrigatorio=False)

        consulta.medico_id, consulta.inicio, consulta.fim, consulta.status = medico_id, inicio, fim, status
        consulta.save(db_session)
        db_session.refresh(consulta)
        return jsonify(consulta.serialize_consulta()), 200
    except Exception:
        db_session.rollback()
        raise
    finally:
        db_session.close()
