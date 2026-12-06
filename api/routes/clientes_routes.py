from flask import Blueprint, jsonify, request
from sqlalchemy import select

from auth import roles_required
from models import Cliente, session_local
from services.validacao import ErroApi, corpo_json, texto

bp = Blueprint("clientes", __name__)


def preencher(cliente, dados):
    cliente.nome = texto(dados, "nome", 120)
    cliente.telefone = texto(dados, "telefone", 20)
    cpf = texto(dados, "cpf", 14, obrigatorio=False)
    if cpf:
        cpf = cpf.replace(".", "").replace("-", "")
        if len(cpf) != 11 or not cpf.isdecimal():
            raise ErroApi("O CPF deve conter 11 dígitos")
    cliente.cpf = cpf


# O cadastro de clientes é único na clínica: o médico precisa encontrar o cliente
# para marcar a consulta. O que é restrito por médico é a agenda.
@bp.route("/clientes", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def listar_clientes():
    db_session = session_local()
    try:
        sql = select(Cliente).order_by(Cliente.nome)
        busca = request.args.get("nome", "").strip()
        if busca:
            sql = sql.where(Cliente.nome.contains(busca, autoescape=True))
        clientes = db_session.execute(sql.limit(100)).scalars()
        return jsonify({"lista_clientes": [c.serialize_cliente() for c in clientes]}), 200
    finally:
        db_session.close()


# O médico também cadastra: sem isso ele não consegue marcar consulta para cliente novo
@bp.route("/clientes", methods=["POST"])
@roles_required("admin", "secretaria", "medico")
def criar_cliente():
    db_session = session_local()
    try:
        cliente = Cliente()
        preencher(cliente, corpo_json())
        cliente.save(db_session)
        return jsonify(cliente.serialize_cliente()), 201
    finally:
        db_session.close()


@bp.route("/clientes/<int:id_cliente>", methods=["PUT"])
@roles_required("admin", "secretaria", "medico")
def editar_cliente(id_cliente):
    db_session = session_local()
    try:
        cliente = db_session.get(Cliente, id_cliente)
        if not cliente:
            raise ErroApi("Cliente não encontrado", 404)
        preencher(cliente, corpo_json())
        cliente.save(db_session)
        return jsonify(cliente.serialize_cliente()), 200
    finally:
        db_session.close()
