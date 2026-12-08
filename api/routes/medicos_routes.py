from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import select
from werkzeug.exceptions import HTTPException

from auth import roles_required
from models import Medico, session_local

bp = Blueprint("medicos", __name__)


@bp.route("/medicos", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def listar_medicos():
    """
    Listar médicos

    ## Resposta (JSON)
        {"lista_medicos": [...]}
    Usuário com papel "medico" enxerga somente o próprio cadastro.
    """
    db_session = session_local()
    try:
        sql_medico = select(Medico).order_by(Medico.nome)
        if g.usuario["papel"] == "medico":
            sql_medico = sql_medico.where(Medico.id_medico == g.usuario["medico_id"])

        resultado_medico = db_session.execute(sql_medico).scalars()
        lista_medicos = [m.serialize_medico() for m in resultado_medico]
        return jsonify({"lista_medicos": lista_medicos}), 200

    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em listar_medicos")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/medicos", methods=["POST"])
@roles_required("admin", "secretaria")
def criar_medico():
    """
    Cadastrar um novo médico (admin e secretaria)

    ## Corpo (JSON)
        {
            "nome": "...", "especialidade": "...",
            "crm": "..."          (opcional: CRM, CRN, CREFITO...)
            "ativo": true         (opcional, padrão true)
        }

    ## Resposta (JSON)
        médico criado + "success": "Médico cadastrado com sucesso!"

    #Erros possíveis:
    400 - campo inexistente, vazio, grande demais ou inválido
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        for campo, limite in (('nome', 120), ('especialidade', 80)):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if not isinstance(dados[campo], str) or not dados[campo].strip():
                return jsonify({"error": "Preencher todos os campos"}), 400
            if len(dados[campo]) > limite:
                return jsonify({"error": f'O campo "{campo}" aceita no máximo {limite} caracteres'}), 400

        nome = dados['nome'].strip()
        especialidade = dados['especialidade'].strip()

        crm = None
        if 'crm' in dados and dados['crm'] not in (None, ""):
            if not isinstance(dados['crm'], str) or len(dados['crm'].strip()) > 30:
                return jsonify({"error": 'O campo "crm" deve ser texto de até 30 caracteres'}), 400
            crm = dados['crm'].strip() or None

        ativo = True
        if 'ativo' in dados:
            if not isinstance(dados['ativo'], bool):
                return jsonify({"error": 'O campo "ativo" deve ser true ou false'}), 400
            ativo = dados['ativo']

        novo_medico = Medico(nome=nome, especialidade=especialidade, crm=crm, ativo=ativo)
        novo_medico.save(db_session)

        resultado = novo_medico.serialize_medico()
        resultado["success"] = "Médico cadastrado com sucesso!"
        return jsonify(resultado), 201

    except HTTPException:
        raise
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em criar_medico")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/medicos/<int:id_medico>", methods=["PUT"])
@roles_required("admin", "secretaria")
def editar_medico(id_medico):
    """
    Editar um médico (admin e secretaria)

    ## Corpo (JSON)
        nome e especialidade são obrigatórios.
        "crm" e "ativo" são opcionais: se não forem enviados, ficam como estão.
        Enviar "crm": "" apaga o CRM.

    ## Resposta (JSON)
        médico editado + "success": "Médico editado com sucesso!"

    #Erros possíveis:
    400 - campo inexistente, vazio, grande demais ou inválido
    404 - médico não encontrado
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        medico = db_session.execute(select(Medico).filter_by(id_medico=id_medico)).scalar()
        if not medico:
            return jsonify({"error": "Médico não encontrado"}), 404

        for campo, limite in (('nome', 120), ('especialidade', 80)):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if not isinstance(dados[campo], str) or not dados[campo].strip():
                return jsonify({"error": "Preencher todos os campos"}), 400
            if len(dados[campo]) > limite:
                return jsonify({"error": f'O campo "{campo}" aceita no máximo {limite} caracteres'}), 400

        nome = dados['nome'].strip()
        especialidade = dados['especialidade'].strip()

        crm = medico.crm
        if 'crm' in dados:
            if dados['crm'] in (None, ""):
                crm = None
            elif not isinstance(dados['crm'], str) or len(dados['crm'].strip()) > 30:
                return jsonify({"error": 'O campo "crm" deve ser texto de até 30 caracteres'}), 400
            else:
                crm = dados['crm'].strip() or None

        ativo = medico.ativo
        if 'ativo' in dados:
            if not isinstance(dados['ativo'], bool):
                return jsonify({"error": 'O campo "ativo" deve ser true ou false'}), 400
            ativo = dados['ativo']

        # atualiza os dados (só depois de validar tudo)
        medico.nome = nome
        medico.especialidade = especialidade
        medico.crm = crm
        medico.ativo = ativo
        medico.save(db_session)

        resultado = medico.serialize_medico()
        resultado["success"] = "Médico editado com sucesso!"
        return jsonify(resultado), 200

    except HTTPException:
        raise
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em editar_medico")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()
