from flask import Blueprint, g, jsonify
from flask_jwt_extended import create_access_token
from sqlalchemy import select

from auth import roles_required
from models import Usuario, session_local
from services.validacao import corpo_json, texto

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["POST"])
def login():
    db_session = session_local()
    try:
        dados = corpo_json()
        email = texto(dados, "email", 160).lower()
        senha = texto(dados, "senha", 128)

        user = db_session.execute(select(Usuario).where(Usuario.email == email)).scalar()

        if not user or not user.ativo or not user.check_password_hash(senha):
            return jsonify({"error": "Credenciais inválidas"}), 401

        access_token = create_access_token(identity=str(user.id_usuario))
        return jsonify(access_token=access_token, usuario=user.serialize_usuario()), 200
    finally:
        db_session.close()


@bp.route("/me", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def me():
    return jsonify(g.usuario), 200
