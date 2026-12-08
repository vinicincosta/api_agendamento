from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import or_, select
from werkzeug.exceptions import HTTPException

from auth import roles_required
from models import Bloqueio, Consulta, Medico, session_local
from services.agenda import STATUS_OCUPAM
from services.validacao import ErroApi, data_hora, inteiro

bp = Blueprint("bloqueios", __name__)


@bp.route("/bloqueios", methods=["GET"])
@roles_required("admin", "secretaria", "medico")
def listar_bloqueios():
    """
    Listar bloqueios de agenda (feriados, recessos, férias e folgas)

    ## Resposta (JSON)
        {"lista_bloqueios": [...]}
    Usuário com papel "medico" vê os bloqueios da clínica toda e os dele.
    """
    db_session = session_local()
    try:
        sql_bloqueio = select(Bloqueio).order_by(Bloqueio.inicio)
        if g.usuario["papel"] == "medico":
            sql_bloqueio = sql_bloqueio.where(
                or_(Bloqueio.medico_id.is_(None), Bloqueio.medico_id == g.usuario["medico_id"]))

        resultado_bloqueio = db_session.execute(sql_bloqueio).scalars()
        lista_bloqueios = [b.serialize_bloqueio() for b in resultado_bloqueio]
        return jsonify({"lista_bloqueios": lista_bloqueios}), 200

    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception("Erro inesperado em listar_bloqueios")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/bloqueios", methods=["POST"])
@roles_required("admin", "secretaria")
def criar_bloqueio():
    """
    Cadastrar um bloqueio de agenda (admin e secretaria)

    ## Corpo (JSON)
        {
            "inicio": "2026-12-25T00:00", "fim": "2026-12-26T00:00",
            "motivo": "Natal",
            "medico_id": 1        (opcional: sem ele, o bloqueio vale para a clínica toda)
        }

    ## Resposta (JSON)
        bloqueio criado + "success": "Bloqueio cadastrado com sucesso!"

    #Erros possíveis:
    400 - campo inexistente, vazio ou inválido
    404 - médico não encontrado
    409 - já existem consultas no período (nada é cancelado sozinho; remarque ou cancele antes)
    """
    db_session = session_local()
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"error": "Envie um JSON válido"}), 400

        for campo in ('inicio', 'fim', 'motivo'):
            if campo not in dados:
                return jsonify({'error': f'Campo inexistente: {campo}'}), 400
            if dados[campo] is None or dados[campo] == "":
                return jsonify({"error": "Preencher todos os campos"}), 400

        if not isinstance(dados['motivo'], str) or not dados['motivo'].strip():
            return jsonify({"error": "Preencher todos os campos"}), 400
        if len(dados['motivo'].strip()) > 160:
            return jsonify({"error": 'O campo "motivo" aceita no máximo 160 caracteres'}), 400

        motivo = dados['motivo'].strip()
        inicio = data_hora(dados['inicio'], 'inicio')
        fim = data_hora(dados['fim'], 'fim')
        if fim <= inicio:
            return jsonify({"error": "O fim deve ser depois do início"}), 400

        medico_id = None
        if dados.get('medico_id') is not None:
            medico_id = inteiro(dados['medico_id'], 'medico_id')

        # Trava os médicos afetados (sempre na mesma ordem) para ninguém marcar no meio
        sql_medicos = select(Medico).order_by(Medico.id_medico).with_for_update()
        if medico_id is not None:
            sql_medicos = sql_medicos.where(Medico.id_medico == medico_id)
        medicos = db_session.execute(sql_medicos).scalars().all()
        if medico_id is not None and not medicos:
            return jsonify({"error": "Médico não encontrado"}), 404

        sql_consultas = (select(Consulta)
                         .where(Consulta.status.in_(STATUS_OCUPAM))
                         .where(Consulta.inicio < fim, Consulta.fim > inicio))
        if medico_id is not None:
            sql_consultas = sql_consultas.where(Consulta.medico_id == medico_id)
        consultas_afetadas = db_session.execute(sql_consultas).scalars().all()
        if consultas_afetadas:
            # Não cancela sozinho: alguém precisa avisar os clientes
            return jsonify({
                "error": "Há consultas nesse período. Remarque ou cancele antes de bloquear.",
                "consultas": [c.serialize_consulta() for c in consultas_afetadas],
            }), 409

        novo_bloqueio = Bloqueio(medico_id=medico_id, inicio=inicio, fim=fim, motivo=motivo)
        novo_bloqueio.save(db_session)

        resultado = novo_bloqueio.serialize_bloqueio()
        resultado["success"] = "Bloqueio cadastrado com sucesso!"
        return jsonify(resultado), 201

    except ErroApi as e:
        db_session.rollback()
        return jsonify({"error": e.mensagem}), e.status
    except HTTPException:
        raise
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em criar_bloqueio")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()


@bp.route("/bloqueios/<int:id_bloqueio>", methods=["DELETE"])
@roles_required("admin", "secretaria")
def deletar_bloqueio(id_bloqueio):
    """
    Remover um bloqueio de agenda (admin e secretaria)

    ## Resposta (JSON)
        {"success": "Bloqueio removido com sucesso!", "id_bloqueio": 1}

    #Erros possíveis:
    404 - bloqueio não encontrado
    """
    db_session = session_local()
    try:
        bloqueio = db_session.execute(select(Bloqueio).filter_by(id_bloqueio=id_bloqueio)).scalar()
        if not bloqueio:
            return jsonify({"error": "Bloqueio não encontrado"}), 404

        db_session.delete(bloqueio)
        db_session.commit()
        return jsonify({"success": "Bloqueio removido com sucesso!", "id_bloqueio": id_bloqueio}), 200

    except HTTPException:
        raise
    except Exception:
        db_session.rollback()
        current_app.logger.exception("Erro inesperado em deletar_bloqueio")
        return jsonify({"error": "Erro interno"}), 500
    finally:
        db_session.close()
