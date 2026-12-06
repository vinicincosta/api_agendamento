from flask import Blueprint, g, jsonify
from sqlalchemy import select

from auth import roles_required
from models import Medico, session_local
from services.validacao import ErroApi, booleano, corpo_json, texto

bp = Blueprint("medicos", __name__)


def preencher(medico, dados):
    medico.nome = texto(dados, "nome", 120)
    medico.especialidade = texto(dados, "especialidade", 80)
    medico.crm = texto(dados, "crm", 30, obrigatorio=False)
    if "ativo" in dados:
        medico.ativo = booleano(dados["ativo"], "ativo")


@bp.route("/medicos", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def listar_medicos():
    db_session = session_local()
    try:
        sql = select(Medico).order_by(Medico.nome)
        if g.usuario["papel"] == "medico":
            sql = sql.where(Medico.id_medico == g.usuario["medico_id"])
        medicos = db_session.execute(sql).scalars()
        return jsonify({"lista_medicos": [m.serialize_medico() for m in medicos]}), 200
    finally:
        db_session.close()


@bp.route("/medicos", methods=["POST"])
@roles_required("admin", "secretaria")
def criar_medico():
    db_session = session_local()
    try:
        medico = Medico(ativo=True)
        preencher(medico, corpo_json())
        medico.save(db_session)
        return jsonify(medico.serialize_medico()), 201
    finally:
        db_session.close()


@bp.route("/medicos/<int:id_medico>", methods=["PUT"])
@roles_required("admin", "secretaria")
def editar_medico(id_medico):
    db_session = session_local()
    try:
        medico = db_session.get(Medico, id_medico)
        if not medico:
            raise ErroApi("Médico não encontrado", 404)
        preencher(medico, corpo_json())
        medico.save(db_session)
        return jsonify(medico.serialize_medico()), 200
    finally:
        db_session.close()
