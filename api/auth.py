from functools import wraps

from flask import g, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import Usuario, session_local


def roles_required(*roles):
    """
    Exige um token válido e um dos papéis informados.
    Já inclui o @jwt_required(), para ninguém esquecer.
    O usuário logado fica em g.usuario.

        @bp.route('/medicos', methods=['POST'])
        @roles_required('admin')
        def criar_medico():
    """

    def wrapper(fn):
        @wraps(fn)
        @jwt_required()
        def decorated(*args, **kwargs):
            db_session = session_local()
            try:
                usuario = db_session.get(Usuario, int(get_jwt_identity()))
                if not usuario or not usuario.ativo or usuario.papel not in roles:
                    return jsonify({"error": "Acesso negado"}), 403
                g.usuario = usuario.serialize_usuario()
            finally:
                db_session.close()
            return fn(*args, **kwargs)

        return decorated

    return wrapper
