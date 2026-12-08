from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from auth import roles_required
from models import Medico, Usuario, session_local
from services.validacao import ErroApi, inteiro

bp = Blueprint("usuarios", __name__)

PAPEIS = ("admin", "secretaria", "medico")


@bp.route("/usuarios", methods=["GET"])
@roles_required("admin")
def listar_usuarios():
    """
    Listar todos os usuários (somente admin)

    ## Resposta (JSON)
        {"lista_usuarios": [...]}
    A senha (hash) nunca é devolvida.
    """
    db_session = session_local()
    try:
        usuarios = db_session.execute(select(Usuario).order_by(Usuario.nome)).scalars()
        lista_usuarios = [u.serialize_usuario() for u in usuarios]
        return jsonify({"lista_usuarios": lista_usuarios}), 200

    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em listar_usuarios")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/usuarios", methods=["POST"])
@roles_required("admin")
def criar_usuario():
    """
    Cadastrar um novo usuário de login (somente admin)

    ## Corpo (JSON)
        {
            "nome": "...", "email": "...", "senha": "mínimo 8 caracteres",
            "papel": "admin" | "secretaria" | "medico",
            "medico_id": 1        (obrigatório quando o papel for "medico")
        }

    ## Resposta (JSON)
        usuário criado + "success": "Usuário criado com sucesso!"

    #Erros possíveis:
    400 - campo inexistente, vazio, grande demais ou inválido
    404 - médico não encontrado
    409 - e-mail já usado ou médico já vinculado a outro usuário
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        for campo, limite in (('nome', 120), ('email', 160), ('papel', 20), ('senha', 128)):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if not isinstance(dados[campo], str) or not dados[campo].strip():
                return jsonify({"error": "Preencher todos os campos"}), 400
            if len(dados[campo]) > limite:
                return jsonify({"error": f'O campo "{campo}" aceita no máximo {limite} caracteres'}), 400

        nome = dados['nome'].strip()
        email = dados['email'].strip().lower()
        papel = dados['papel'].strip()
        senha = dados['senha']
        medico_id = None

        if "@" not in email:
            return jsonify({"error": "E-mail inválido"}), 400

        if papel not in PAPEIS:
            return jsonify({"error": "Papel inválido: use admin, secretaria ou medico"}), 400

        if len(senha) < 8:
            return jsonify({"error": "A senha precisa ter pelo menos 8 caracteres"}), 400

        # Usuário médico precisa estar ligado a um médico cadastrado
        if papel == "medico":
            if 'medico_id' not in dados:
                return jsonify({'error': 'Campo inexistente: medico_id'}), 400
            medico_id = inteiro(dados['medico_id'], 'medico_id')

            medico = db_session.execute(select(Medico).filter_by(id_medico=medico_id)).scalar()
            if not medico:
                return jsonify({"error": "Médico não encontrado"}), 404

            ja_vinculado = db_session.execute(select(Usuario).filter_by(medico_id=medico_id)).scalar()
            if ja_vinculado:
                return jsonify({"error": "Esse médico já tem um usuário de login"}), 409

        # Verificar se o usuário já existe
        usuario_existente = db_session.execute(select(Usuario).filter_by(email=email)).scalar()
        if usuario_existente:
            return jsonify({"error": "Usuário já existe"}), 409

        novo_usuario = Usuario(nome=nome, email=email, papel=papel, medico_id=medico_id, ativo=True)
        novo_usuario.set_senha_hash(senha)
        novo_usuario.save(db_session)

        resultado = novo_usuario.serialize_usuario()
        resultado["success"] = "Usuário criado com sucesso!"
        return jsonify(resultado), 201

    except ErroApi as e:
        db_session.rollback()
        return jsonify({"error": e.mensagem}), e.status
    except HTTPException:
        raise
    except IntegrityError:
        db_session.rollback()
        return jsonify({"error": "E-mail ou médico já vinculado a outro usuário"}), 409
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em criar_usuario")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/usuarios/<int:id_usuario>", methods=["PUT"])
@roles_required("admin")
def editar_usuario(id_usuario):
    """
    Editar um usuário (somente admin)

    ## Corpo (JSON)
        nome, email e papel são obrigatórios.
        "senha" é opcional: só envie para trocá-la (mínimo 8 caracteres).
        "ativo" é opcional (true/false) e serve para desativar o acesso.
        "medico_id" é obrigatório quando o papel for "medico".

    ## Resposta (JSON)
        usuário editado + "success": "Usuário editado com sucesso!"

    #Erros possíveis:
    400 - dados inválidos ou tentativa de remover o próprio acesso de admin
    404 - usuário ou médico não encontrado
    409 - e-mail já usado ou médico já vinculado a outro usuário
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        usuario = db_session.execute(select(Usuario).filter_by(id_usuario=id_usuario)).scalar()
        if not usuario:
            return jsonify({"error": "Usuário não encontrado"}), 404

        for campo, limite in (('nome', 120), ('email', 160), ('papel', 20)):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if not isinstance(dados[campo], str) or not dados[campo].strip():
                return jsonify({"error": "Preencher todos os campos"}), 400
            if len(dados[campo]) > limite:
                return jsonify({"error": f'O campo "{campo}" aceita no máximo {limite} caracteres'}), 400

        nome = dados['nome'].strip()
        email = dados['email'].strip().lower()
        papel = dados['papel'].strip()
        medico_id = None

        if "@" not in email:
            return jsonify({"error": "E-mail inválido"}), 400

        if papel not in PAPEIS:
            return jsonify({"error": "Papel inválido: use admin, secretaria ou medico"}), 400

        # Senha só é trocada se vier preenchida
        nova_senha = None
        if 'senha' in dados and dados['senha'] not in (None, ""):
            if not isinstance(dados['senha'], str) or not 8 <= len(dados['senha']) <= 128:
                return jsonify({"error": "A senha precisa ter de 8 a 128 caracteres"}), 400
            nova_senha = dados['senha']

        ativo = usuario.ativo
        if 'ativo' in dados:
            if not isinstance(dados['ativo'], bool):
                return jsonify({"error": 'O campo "ativo" deve ser true ou false'}), 400
            ativo = dados['ativo']

        # Impede o admin de se trancar para fora do sistema
        if id_usuario == g.usuario["id_usuario"] and (papel != "admin" or not ativo):
            return jsonify({"error": "Você não pode remover o seu próprio acesso de admin"}), 400

        if papel == "medico":
            if 'medico_id' not in dados:
                return jsonify({'error': 'Campo inexistente: medico_id'}), 400
            medico_id = inteiro(dados['medico_id'], 'medico_id')

            medico = db_session.execute(select(Medico).filter_by(id_medico=medico_id)).scalar()
            if not medico:
                return jsonify({"error": "Médico não encontrado"}), 404

            ja_vinculado = db_session.execute(
                select(Usuario).where(Usuario.medico_id == medico_id, Usuario.id_usuario != id_usuario)
            ).scalar()
            if ja_vinculado:
                return jsonify({"error": "Esse médico já tem um usuário de login"}), 409

        email_usado = db_session.execute(
            select(Usuario).where(Usuario.email == email, Usuario.id_usuario != id_usuario)
        ).scalar()
        if email_usado:
            return jsonify({"error": "Esse e-mail já está em uso"}), 409

        # atualiza os dados (só depois de validar tudo)
        usuario.nome = nome
        usuario.email = email
        usuario.papel = papel
        usuario.medico_id = medico_id
        usuario.ativo = ativo
        if nova_senha:
            usuario.set_senha_hash(nova_senha)
        usuario.save(db_session)

        resultado = usuario.serialize_usuario()
        resultado["success"] = "Usuário editado com sucesso!"
        return jsonify(resultado), 200

    except ErroApi as e:
        db_session.rollback()
        return jsonify({"error": e.mensagem}), e.status
    except HTTPException:
        raise
    except IntegrityError:
        db_session.rollback()
        return jsonify({"error": "E-mail ou médico já vinculado a outro usuário"}), 409
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em editar_usuario")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()
