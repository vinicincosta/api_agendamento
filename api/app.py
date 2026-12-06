from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

import config
from routes import (auth_routes, bloqueios_routes, clientes_routes, consultas_routes,
                    medicos_routes, usuarios_routes)
from services.validacao import ErroApi

app = Flask(__name__)
app.config["JWT_SECRET_KEY"] = config.JWT_SECRET_KEY
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = config.JWT_EXPIRACAO
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
JWTManager(app)
if config.CORS_ORIGINS:
    CORS(app, origins=config.CORS_ORIGINS)

for modulo in (auth_routes, usuarios_routes, medicos_routes, clientes_routes,
               consultas_routes, bloqueios_routes):
    app.register_blueprint(modulo.bp)


@app.route("/")
def pagina_inicial():
    return jsonify({"api": "Agendamento de consultas"})


@app.errorhandler(ErroApi)
def erro_api(e):
    return jsonify({"error": e.mensagem}), e.status


@app.errorhandler(IntegrityError)
def erro_duplicado(e):
    return jsonify({"error": "Registro duplicado (e-mail, CPF ou médico já vinculado)"}), 409


@app.errorhandler(HTTPException)
def erro_http(e):
    return jsonify({"error": e.description}), e.code


@app.errorhandler(Exception)
def erro_inesperado(e):
    app.logger.exception("Erro inesperado")  # detalhe vai para o log, não para o cliente
    return jsonify({"error": "Erro interno"}), 500


if __name__ == "__main__":
    # Só para desenvolvimento. Em produção use gunicorn.
    app.run(host="127.0.0.1", port=5000)
