from flask import Blueprint, g, jsonify
from sqlalchemy import or_, select

from auth import roles_required
from models import Bloqueio, Consulta, Medico, session_local
from services.agenda import STATUS_OCUPAM
from services.validacao import ErroApi, corpo_json, data_hora, inteiro, texto

bp = Blueprint("bloqueios", __name__)


@bp.route("/bloqueios", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def listar_bloqueios():
    db_session = session_local()
    try:
        sql = select(Bloqueio).order_by(Bloqueio.inicio)
        if g.usuario["papel"] == "medico":
            sql = sql.where(or_(Bloqueio.medico_id.is_(None), Bloqueio.medico_id == g.usuario["medico_id"]))
        bloqueios = db_session.execute(sql).scalars()
        return jsonify({"lista_bloqueios": [b.serialize_bloqueio() for b in bloqueios]}), 200
    finally:
        db_session.close()


@bp.route("/bloqueios", methods=["POST"])
@roles_required("admin", "secretaria")
def criar_bloqueio():
    db_session = session_local()
    try:
        dados = corpo_json()
        inicio = data_hora(dados.get("inicio"), "inicio")
        fim = data_hora(dados.get("fim"), "fim")
        if fim <= inicio:
            raise ErroApi("O fim deve ser depois do início")
        motivo = texto(dados, "motivo", 160)
        medico_id = None
        if dados.get("medico_id") is not None:
            medico_id = inteiro(dados["medico_id"], "medico_id")

        # Trava os médicos afetados (sempre na mesma ordem) para ninguém marcar no meio
        sql_medicos = select(Medico).order_by(Medico.id_medico).with_for_update()
        if medico_id is not None:
            sql_medicos = sql_medicos.where(Medico.id_medico == medico_id)
        medicos = db_session.execute(sql_medicos).scalars().all()
        if medico_id is not None and not medicos:
            raise ErroApi("Médico não encontrado", 404)

        sql = (select(Consulta)
               .where(Consulta.status.in_(STATUS_OCUPAM))
               .where(Consulta.inicio < fim, Consulta.fim > inicio))
        if medico_id is not None:
            sql = sql.where(Consulta.medico_id == medico_id)
        afetadas = db_session.execute(sql).scalars().all()
        if afetadas:
            # Não cancela sozinho: alguém precisa avisar os clientes
            return jsonify({
                "error": "Há consultas nesse período. Remarque ou cancele antes de bloquear.",
                "consultas": [c.serialize_consulta() for c in afetadas],
            }), 409

        bloqueio = Bloqueio(medico_id=medico_id, inicio=inicio, fim=fim, motivo=motivo)
        bloqueio.save(db_session)
        return jsonify(bloqueio.serialize_bloqueio()), 201
    finally:
        db_session.close()


@bp.route("/bloqueios/<int:id_bloqueio>", methods=["DELETE"])
@roles_required("admin", "secretaria")
def deletar_bloqueio(id_bloqueio):
    db_session = session_local()
    try:
        bloqueio = db_session.get(Bloqueio, id_bloqueio)
        if not bloqueio:
            raise ErroApi("Bloqueio não encontrado", 404)
        db_session.delete(bloqueio)
        db_session.commit()
        return jsonify({"success": "Bloqueio removido"}), 200
    finally:
        db_session.close()
