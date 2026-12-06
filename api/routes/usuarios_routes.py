from flask import Blueprint, g, jsonify
from sqlalchemy import select

from auth import roles_required
from models import Medico, Usuario, session_local
from services.validacao import ErroApi, booleano, corpo_json, inteiro, texto

bp = Blueprint("usuarios", __name__)

PAPEIS = ("admin", "secretaria", "medico")


def preencher(db_session, usuario, dados):
    """Valida e aplica os dados. Usada no POST e no PUT."""
    usuario.nome = texto(dados, "nome", 120)
    usuario.email = texto(dados, "email", 160).lower()
    usuario.papel = texto(dados, "papel", 20)
    if usuario.papel not in PAPEIS:
        raise ErroApi("Papel inválido: use admin, secretaria ou medico")

    usuario.medico_id = None
    if usuario.papel == "medico":
        usuario.medico_id = inteiro(dados.get("medico_id"), "medico_id")
        if not db_session.get(Medico, usuario.medico_id):
            raise ErroApi("Médico não encontrado", 404)

    senha = texto(dados, "senha", 128, obrigatorio=usuario.id_usuario is None)
    if senha:
        if len(senha) < 8:
            raise ErroApi("A senha precisa ter pelo menos 8 caracteres")
        usuario.set_senha_hash(senha)


@bp.route("/usuarios", methods=["GET"])
@roles_required("admin")
def listar_usuarios():
    db_session = session_local()
    try:
        usuarios = db_session.execute(select(Usuario).order_by(Usuario.nome)).scalars()
        return jsonify({"lista_usuarios": [u.serialize_usuario() for u in usuarios]}), 200
    finally:
        db_session.close()


@bp.route("/usuarios", methods=["POST"])
@roles_required("admin")
def criar_usuario():
    db_session = session_local()
    try:
        usuario = Usuario(ativo=True)
        with db_session.no_autoflush:
            preencher(db_session, usuario, corpo_json())
        usuario.save(db_session)
        return jsonify(usuario.serialize_usuario()), 201
    finally:
        db_session.close()


@bp.route("/usuarios/<int:id_usuario>", methods=["PUT"])
@roles_required("admin")
def editar_usuario(id_usuario):
    db_session = session_local()
    try:
        usuario = db_session.get(Usuario, id_usuario)
        if not usuario:
            raise ErroApi("Usuário não encontrado", 404)

        dados = corpo_json()
        with db_session.no_autoflush:
            preencher(db_session, usuario, dados)
        if "ativo" in dados:
            usuario.ativo = booleano(dados["ativo"], "ativo")

        # Impede o admin de se trancar para fora do sistema
        if id_usuario == g.usuario["id_usuario"] and (usuario.papel != "admin" or not usuario.ativo):
            raise ErroApi("Você não pode remover o seu próprio acesso de admin")

        usuario.save(db_session)
        return jsonify(usuario.serialize_usuario()), 200
    finally:
        db_session.close()
