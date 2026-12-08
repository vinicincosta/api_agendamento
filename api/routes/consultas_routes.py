from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

import config
from auth import roles_required
from models import Cliente, Consulta, Medico, session_local
from services.agenda import STATUS_VALIDOS, travar_medico, validar_horario
from services.validacao import ErroApi, data_hora, inteiro

bp = Blueprint("consultas", __name__)

TODOS = ("admin", "secretaria", "medico")


@bp.route("/consultas", methods=["GET"])
@roles_required(*TODOS)
def listar_consultas():
    """
    Listar consultas (no máximo 500 por chamada, em ordem de horário)

    ## Parâmetros opcionais
        ?medico_id=1&de=2026-12-07T00:00&ate=2026-12-12T00:00
    Usuário com papel "medico" só enxerga a própria agenda.

    ## Resposta (JSON)
        {"lista_consultas": [...]}

    #Erros possíveis:
    400 - filtro com valor inválido
    403 - médico pedindo a agenda de outro médico
    """
    db_session = session_local()
    try:
        sql_consulta = select(Consulta).order_by(Consulta.inicio)

        filtro_medico = request.args.get('medico_id')
        if filtro_medico is not None:
            filtro_medico = inteiro(filtro_medico, 'medico_id')

        if g.usuario["papel"] == "medico":
            if filtro_medico is not None and filtro_medico != g.usuario["medico_id"]:
                return jsonify({"error": "Médico só pode acessar a própria agenda"}), 403
            filtro_medico = g.usuario["medico_id"]

        if filtro_medico is not None:
            sql_consulta = sql_consulta.where(Consulta.medico_id == filtro_medico)

        if request.args.get('de'):
            sql_consulta = sql_consulta.where(Consulta.inicio >= data_hora(request.args['de'], 'de'))
        if request.args.get('ate'):
            sql_consulta = sql_consulta.where(Consulta.inicio < data_hora(request.args['ate'], 'ate'))

        resultado_consulta = db_session.execute(sql_consulta.limit(500)).scalars()
        lista_consultas = [c.serialize_consulta() for c in resultado_consulta]
        return jsonify({"lista_consultas": lista_consultas}), 200

    except ErroApi as e:
        return jsonify({"error": e.mensagem}), e.status
    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em listar_consultas")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/consultas/<int:id_consulta>", methods=["GET"])
@roles_required(*TODOS)
def get_consulta(id_consulta):
    """
    Buscar uma consulta

    ## Resposta (JSON)
        a consulta

    #Erros possíveis:
    404 - consulta não encontrada (também quando é de outro médico)
    """
    db_session = session_local()
    try:
        consulta = db_session.execute(select(Consulta).filter_by(id_consulta=id_consulta)).scalar()

        # 404 também para consulta de outro médico, para não revelar que ela existe
        if not consulta or (g.usuario["papel"] == "medico" and consulta.medico_id != g.usuario["medico_id"]):
            return jsonify({"error": "Consulta não encontrada"}), 404

        return jsonify(consulta.serialize_consulta()), 200

    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em get_consulta")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/consultas", methods=["POST"])
@roles_required(*TODOS)
def criar_consulta():
    """
    Cadastrar uma nova consulta

    ## Corpo (JSON)
        {
            "medico_id": 1,                  (médico logado não precisa enviar)
            "cliente_id": 1,
            "inicio": "2026-12-07T09:00",    (horário de Brasília)
            "fim": "2026-12-07T09:30",       (opcional: sem ele, dura 30 minutos)
            "observacao": "..."              (opcional)
        }

    ## Resposta (JSON)
        consulta criada + "success": "Consulta cadastrada com sucesso!"

    #Erros possíveis:
    400 - campo inexistente/inválido, fora do expediente, fim de semana, almoço ou passado
    403 - médico marcando na agenda de outro médico
    404 - médico ou cliente não encontrado
    409 - médico já tem consulta no horário, ou a agenda está bloqueada
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        campos = ['cliente_id', 'inicio']
        if g.usuario["papel"] != "medico":
            campos.append('medico_id')

        for campo in campos:
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if dados[campo] is None or dados[campo] == "":
                return jsonify({"error": "Preencher todos os campos"}), 400

        # Médico só marca na própria agenda, mesmo que mande outro id no JSON
        if g.usuario["papel"] == "medico":
            medico_id = g.usuario["medico_id"]
            if dados.get('medico_id') is not None and inteiro(dados['medico_id'], 'medico_id') != medico_id:
                return jsonify({"error": "Médico só pode acessar a própria agenda"}), 403
        else:
            medico_id = inteiro(dados['medico_id'], 'medico_id')

        cliente_id = inteiro(dados['cliente_id'], 'cliente_id')
        inicio = data_hora(dados['inicio'], 'inicio')

        if dados.get('fim') not in (None, ""):
            fim = data_hora(dados['fim'], 'fim')
        else:
            fim = inicio + timedelta(minutes=config.DURACAO_PADRAO_MIN)

        observacao = None
        if dados.get('observacao') not in (None, ""):
            if not isinstance(dados['observacao'], str) or len(dados['observacao'].strip()) > 500:
                return jsonify({"error": 'O campo "observacao" deve ser texto de até 500 caracteres'}), 400
            observacao = dados['observacao'].strip() or None

        # A trava vale até o commit: a checagem de conflito e a gravação ficam na mesma transação
        travar_medico(db_session, medico_id)

        cliente = db_session.execute(select(Cliente).filter_by(id_cliente=cliente_id)).scalar()
        if not cliente:
            return jsonify({"error": "Cliente não encontrado"}), 404

        validar_horario(db_session, medico_id, inicio, fim)

        nova_consulta = Consulta(medico_id=medico_id, cliente_id=cliente_id, inicio=inicio,
                                 fim=fim, status="agendada", observacao=observacao)
        nova_consulta.save(db_session)

        resultado = nova_consulta.serialize_consulta()
        resultado["success"] = "Consulta cadastrada com sucesso!"
        return jsonify(resultado), 201

    except ErroApi as e:
        db_session.rollback()
        return jsonify({"error": e.mensagem}), e.status
    except HTTPException:
        raise
    except IntegrityError:
        db_session.rollback()
        return jsonify({"error": "Médico ou cliente inválido"}), 409
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em criar_consulta")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/consultas/<int:id_consulta>", methods=["PUT"])
@roles_required(*TODOS)
def editar_consulta(id_consulta):
    """
    Editar uma consulta. Envie só o que mudar.

    ## Corpo (JSON), todos opcionais (pelo menos um)
        medico_id, cliente_id, inicio, fim, status, observacao
    Para cancelar: {"status": "cancelada"}  (a consulta não é apagada, e o horário fica livre)
    Status válidos: agendada, realizada, faltou, cancelada
    Ao mudar só o "inicio", a duração atual é mantida.

    ## Resposta (JSON)
        consulta editada + "success": "Consulta editada com sucesso!"

    #Erros possíveis:
    400 - nada para atualizar, valor inválido, fora do expediente, fim de semana, almoço ou passado
    403 - médico tentando passar a consulta para outro médico
    404 - consulta, médico ou cliente não encontrado
    409 - conflito de horário, agenda bloqueada ou consulta alterada por outra pessoa
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        if not any(campo in dados for campo in ('medico_id', 'cliente_id', 'inicio', 'fim', 'status', 'observacao')):
            return jsonify({"error": "Nenhum campo para atualizar"}), 400

        consulta = db_session.execute(select(Consulta).filter_by(id_consulta=id_consulta)).scalar()

        # 404 também para consulta de outro médico, para não revelar que ela existe
        if not consulta or (g.usuario["papel"] == "medico" and consulta.medico_id != g.usuario["medico_id"]):
            return jsonify({"error": "Consulta não encontrada"}), 404

        # Foto da consulta antes de qualquer mudança (usada para detectar edição simultânea)
        medico_atual, inicio_atual, fim_atual, status_atual = (
            consulta.medico_id, consulta.inicio, consulta.fim, consulta.status)

        medico_id = medico_atual
        if 'medico_id' in dados:
            medico_id = inteiro(dados['medico_id'], 'medico_id')
            if g.usuario["papel"] == "medico" and medico_id != g.usuario["medico_id"]:
                return jsonify({"error": "Médico só pode acessar a própria agenda"}), 403
            if medico_id != medico_atual:
                medico = db_session.execute(select(Medico).filter_by(id_medico=medico_id)).scalar()
                if not medico:
                    return jsonify({"error": "Médico não encontrado"}), 404

        status = status_atual
        if 'status' in dados:
            if dados['status'] not in STATUS_VALIDOS:
                return jsonify({"error": "Status inválido: " + ", ".join(STATUS_VALIDOS)}), 400
            status = dados['status']

        inicio, fim = inicio_atual, fim_atual
        if 'inicio' in dados:
            inicio = data_hora(dados['inicio'], 'inicio')
            fim = inicio + (fim_atual - inicio_atual)
        if 'fim' in dados:
            fim = data_hora(dados['fim'], 'fim')
        if fim <= inicio:
            return jsonify({"error": "O fim deve ser depois do início"}), 400

        cliente_id = consulta.cliente_id
        if 'cliente_id' in dados:
            cliente_id = inteiro(dados['cliente_id'], 'cliente_id')
            cliente = db_session.execute(select(Cliente).filter_by(id_cliente=cliente_id)).scalar()
            if not cliente:
                return jsonify({"error": "Cliente não encontrado"}), 404

        observacao = consulta.observacao
        if 'observacao' in dados:
            if dados['observacao'] in (None, ""):
                observacao = None
            elif not isinstance(dados['observacao'], str) or len(dados['observacao'].strip()) > 500:
                return jsonify({"error": 'O campo "observacao" deve ser texto de até 500 caracteres'}), 400
            else:
                observacao = dados['observacao'].strip() or None

        # Só revalida o horário quando ele (ou o médico) muda, ou quando uma consulta cancelada volta
        mudou_horario = (inicio, fim, medico_id) != (inicio_atual, fim_atual, medico_atual)
        reativou = status_atual == "cancelada" and status != "cancelada"
        precisa_validar = status != "cancelada" and (mudou_horario or reativou)

        if precisa_validar:
            travar_medico(db_session, medico_id)

        # Trava a linha da consulta e relê: outra pessoa pode ter alterado enquanto esperávamos a vez
        db_session.refresh(consulta, with_for_update=True)
        if (consulta.medico_id, consulta.inicio, consulta.fim, consulta.status) != (
                medico_atual, inicio_atual, fim_atual, status_atual):
            return jsonify({"error": "A consulta foi alterada por outra pessoa. Recarregue."}), 409

        if precisa_validar:
            validar_horario(db_session, medico_id, inicio, fim, ignorar_id=id_consulta)

        # atualiza os dados (só depois de validar tudo)
        consulta.medico_id = medico_id
        consulta.cliente_id = cliente_id
        consulta.inicio = inicio
        consulta.fim = fim
        consulta.status = status
        consulta.observacao = observacao
        consulta.save(db_session)

        db_session.refresh(consulta)
        resultado = consulta.serialize_consulta()
        resultado["success"] = "Consulta editada com sucesso!"
        return jsonify(resultado), 200

    except ErroApi as e:
        db_session.rollback()
        return jsonify({"error": e.mensagem}), e.status
    except HTTPException:
        raise
    except IntegrityError:
        db_session.rollback()
        return jsonify({"error": "Médico ou cliente inválido"}), 409
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em editar_consulta")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()
