# API de Agendamento de Consultas

## Rodar localmente
    python -m venv .venv
    .venv\Scripts\activate        # Linux/Mac: source .venv/bin/activate
    pip install -r requirements.txt
    copy .env.example .env        # preencha DATABASE_URL e JWT_SECRET_KEY
    python criar_admin.py         # cria as tabelas e o primeiro admin
    python app.py

O banco `agenda` precisa existir no MySQL (CREATE DATABASE agenda CHARACTER SET utf8mb4;).

## Com Docker
    docker compose up -d --build
    docker compose exec api python criar_admin.py

## Rotas
Todas, exceto `/login`, exigem `Authorization: Bearer <token>`.

| Rota | Método | Quem |
|---|---|---|
| /login | POST | público |
| /me | GET | todos |
| /usuarios | GET, POST | admin |
| /usuarios/<id> | PUT | admin |
| /medicos | GET | todos (médico vê só ele) |
| /medicos | POST | admin, secretaria |
| /medicos/<id> | PUT | admin, secretaria |
| /clientes | GET, POST | todos (cadastro único da clínica) |
| /clientes/<id> | PUT | todos |
| /consultas | GET, POST | todos (médico só a própria agenda) |
| /consultas/<id> | GET, PUT | todos (médico só a própria agenda) |
| /bloqueios | GET | todos |
| /bloqueios | POST | admin, secretaria |
| /bloqueios/<id> | DELETE | admin, secretaria |

Datas no formato `AAAA-MM-DDTHH:MM`, horário de Brasília.
Consulta não é apagada: PUT com `{"status": "cancelada"}`.
Feriado: bloqueio sem `medico_id`. Férias: bloqueio com `medico_id`.

Exemplo de POST /consultas (sem `fim`, dura 30 min):

    {"medico_id": 1, "cliente_id": 1, "inicio": "2027-01-11T09:00"}

## Pendências antes de ir para produção
- Limite de tentativas no /login
- Backup automático do banco
- Migrações (Alembic): `create_all` não altera tabelas já criadas
- HTTPS (Render e Vercel já fornecem)
