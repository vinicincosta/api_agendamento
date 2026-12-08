from flask import Blueprint, current_app, g, jsonify, request
from flask_jwt_extended import create_access_token
from sqlalchemy import select
from werkzeug.exceptions import HTTPException

from auth import roles_required
from models import Usuario, session_local

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["POST"])
def login():
    """
    Login

    ## Corpo (JSON)
        {"email": "...", "senha": "..."}

    ## Resposta (JSON)
        {"access_token": "...", "usuario": {...}}

    #Erros possíveis:
    400 - JSON inválido ou campos vazios
    401 - Credenciais inválidas (e-mail, senha ou usuário inativo)
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        if 'email' not in dados or 'senha' not in dados:
            return jsonify({'error': 'Campo inexistente'}), 400

        if (not isinstance(dados['email'], str) or not isinstance(dados['senha'], str)
                or not dados['email'].strip() or not dados['senha']):
            return jsonify({"error": "Preencher todos os campos"}), 400

        email = dados['email'].strip().lower()
        senha = dados['senha']

        # Nenhuma senha ou e-mail válido passa desses tamanhos; evita gastar processamento à toa
        if len(email) > 160 or len(senha) > 128:
            return jsonify({"error": "Credenciais inválidas"}), 401

        # Consulta o usuário pelo e-mail
        user = db_session.execute(select(Usuario).where(Usuario.email == email)).scalar()

        # Mesma resposta para "não existe", "inativo" e "senha errada"
        if not user or not user.ativo or not user.check_password_hash(senha):
            return jsonify({"error": "Credenciais inválidas"}), 401

        access_token = create_access_token(identity=str(user.id_usuario))
        return jsonify(access_token=access_token, usuario=user.serialize_usuario()), 200

    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em login")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/me", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def me():
    """
    Dados do usuário logado

    ## Resposta (JSON)
        {"id_usuario": 1, "nome": "...", "email": "...", "papel": "...", "medico_id": null, "ativo": true}
    """
    return jsonify(g.usuario), 200
