from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from auth import roles_required
from models import Cliente, session_local

bp = Blueprint("clientes", __name__)

# O cadastro de clientes é único na clínica: o médico precisa encontrar o cliente
# para marcar a consulta. O que é restrito por médico é a agenda.


@bp.route("/clientes", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def listar_clientes():
    """
    Listar clientes (no máximo 100 por chamada)

    ## Parâmetro opcional
        ?nome=mar   (busca por parte do nome)

    ## Resposta (JSON)
        {"lista_clientes": [...]}
    """
    db_session = session_local()
    try:
        sql_cliente = select(Cliente).order_by(Cliente.nome)

        busca = request.args.get("nome", "").strip()
        if busca:
            sql_cliente = sql_cliente.where(Cliente.nome.contains(busca, autoescape=True))

        resultado_cliente = db_session.execute(sql_cliente.limit(100)).scalars()
        lista_clientes = [c.serialize_cliente() for c in resultado_cliente]
        return jsonify({"lista_clientes": lista_clientes}), 200

    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em listar_clientes")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


# O médico também cadastra: sem isso ele não consegue marcar consulta para cliente novo
@bp.route("/clientes", methods=["POST"])
@roles_required("admin", "secretaria", "medico")
def criar_cliente():
    """
    Cadastrar um novo cliente

    ## Corpo (JSON)
        {"nome": "...", "telefone": "...", "cpf": "123.456.789-01"}
        O cpf é opcional; aceita com ou sem pontuação e é guardado só com números.

    ## Resposta (JSON)
        cliente criado + "success": "Cliente cadastrado com sucesso!"

    #Erros possíveis:
    400 - campo inexistente, vazio, grande demais ou CPF inválido
    409 - CPF já cadastrado
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        for campo, limite in (('nome', 120), ('telefone', 20)):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if not isinstance(dados[campo], str) or not dados[campo].strip():
                return jsonify({"error": "Preencher todos os campos"}), 400
            if len(dados[campo]) > limite:
                return jsonify({"error": f'O campo "{campo}" aceita no máximo {limite} caracteres'}), 400

        nome = dados['nome'].strip()
        telefone = dados['telefone'].strip()

        cpf = None
        if 'cpf' in dados and dados['cpf'] not in (None, ""):
            if not isinstance(dados['cpf'], str):
                return jsonify({"error": "O CPF deve conter 11 dígitos"}), 400
            cpf = dados['cpf'].strip().replace(".", "").replace("-", "")
            if len(cpf) != 11 or not cpf.isdecimal() or not cpf.isascii():
                return jsonify({"error": "O CPF deve conter 11 dígitos"}), 400

            cpf_existente = db_session.execute(select(Cliente).filter_by(cpf=cpf)).scalar()
            if cpf_existente:
                return jsonify({"error": "Este CPF já está cadastrado"}), 409

        novo_cliente = Cliente(nome=nome, telefone=telefone, cpf=cpf)
        novo_cliente.save(db_session)

        resultado = novo_cliente.serialize_cliente()
        resultado["success"] = "Cliente cadastrado com sucesso!"
        return jsonify(resultado), 201

    except HTTPException:
        raise
    except IntegrityError:
        db_session.rollback()
        return jsonify({"error": "Este CPF já está cadastrado"}), 409
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em criar_cliente")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/clientes/<int:id_cliente>", methods=["PUT"])
@roles_required("admin", "secretaria", "medico")
def editar_cliente(id_cliente):
    """
    Editar um cliente

    ## Corpo (JSON)
        nome e telefone são obrigatórios.
        "cpf" é opcional: se não for enviado, fica como está. Enviar "cpf": "" apaga o CPF.

    ## Resposta (JSON)
        cliente editado + "success": "Cliente editado com sucesso!"

    #Erros possíveis:
    400 - campo inexistente, vazio, grande demais ou CPF inválido
    404 - cliente não encontrado
    409 - CPF já cadastrado em outro cliente
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        cliente = db_session.execute(select(Cliente).filter_by(id_cliente=id_cliente)).scalar()
        if not cliente:
            return jsonify({"error": "Cliente não encontrado"}), 404

        for campo, limite in (('nome', 120), ('telefone', 20)):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if not isinstance(dados[campo], str) or not dados[campo].strip():
                return jsonify({"error": "Preencher todos os campos"}), 400
            if len(dados[campo]) > limite:
                return jsonify({"error": f'O campo "{campo}" aceita no máximo {limite} caracteres'}), 400

        nome = dados['nome'].strip()
        telefone = dados['telefone'].strip()

        cpf = cliente.cpf
        if 'cpf' in dados:
            if dados['cpf'] in (None, ""):
                cpf = None
            else:
                if not isinstance(dados['cpf'], str):
                    return jsonify({"error": "O CPF deve conter 11 dígitos"}), 400
                cpf = dados['cpf'].strip().replace(".", "").replace("-", "")
                if len(cpf) != 11 or not cpf.isdecimal() or not cpf.isascii():
                    return jsonify({"error": "O CPF deve conter 11 dígitos"}), 400

                cpf_usado = db_session.execute(
                    select(Cliente).where(Cliente.cpf == cpf, Cliente.id_cliente != id_cliente)
                ).scalar()
                if cpf_usado:
                    return jsonify({"error": "Este CPF já está cadastrado em outro cliente"}), 409

        # atualiza os dados (só depois de validar tudo)
        cliente.nome = nome
        cliente.telefone = telefone
        cliente.cpf = cpf
        cliente.save(db_session)

        resultado = cliente.serialize_cliente()
        resultado["success"] = "Cliente editado com sucesso!"
        return jsonify(resultado), 200

    except HTTPException:
        raise
    except IntegrityError:
        db_session.rollback()
        return jsonify({"error": "Este CPF já está cadastrado em outro cliente"}), 409
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em editar_cliente")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()
