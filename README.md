# API de Agendamento de Consultas

API REST para um sistema de agendamento de consultas médicas. A secretária cadastra as consultas dos clientes e cada médico tem login próprio, vendo apenas a sua agenda. Este repositório é a **API**; a interface web está em [agenda_web](https://github.com/vinicincosta/agenda_web).

> Pagamentos estão fora do escopo desta versão.

<!-- Adicione aqui prints do Insomnia/Postman, se quiser -->

## Funcionalidades

- Autenticação com **JWT** (token válido por 8 horas) e três papéis: `admin`, `secretaria` e `medico`
- CRUD de usuários, médicos, clientes e consultas
- **Isolamento por médico:** o médico só enxerga e altera a própria agenda
- **Sem conflito de horário:** uma consulta não pode se sobrepor a outra do mesmo médico, mesmo com requisições simultâneas (bloqueio de linha no banco)
- Atendimento de segunda a sexta, das 07:00 às 18:00, com duração padrão de 30 minutos (editável)
- Horário de almoço bloqueado (12:00–13:00, configurável)
- **Bloqueios de agenda:** feriados e recessos (clínica toda) ou férias e folgas (um médico)
- Consultas não são apagadas: o cancelamento muda o status para `cancelada`
- Endpoint de **horários livres** por médico e dia, usado pela interface web

## Tecnologias

- Python 3.12 e Flask
- SQLAlchemy 2 (ORM) e PyMySQL
- Flask-JWT-Extended
- MySQL 8.4
- Docker e Docker Compose (banco de dados)
- Gunicorn (produção)

## Estrutura

```
api_agendamento/
├── app.py                  # cria o app e registra as rotas
├── config.py               # variáveis de ambiente e regras da clínica
├── models.py               # tabelas (SQLAlchemy)
├── auth.py                 # controle de acesso por papel
├── criar_admin.py          # cria as tabelas e o primeiro administrador
├── routes/                 # uma pasta de rotas por recurso
│   ├── auth_routes.py
│   ├── usuarios_routes.py
│   ├── medicos_routes.py
│   ├── clientes_routes.py
│   ├── consultas_routes.py
│   └── bloqueios_routes.py
├── services/               # regras de agenda e validações
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Banco de dados

MySQL, banco `agenda`, com as tabelas:

| Tabela | Conteúdo |
|---|---|
| `usuarios` | logins do sistema (nome, e-mail, senha com hash, papel, médico vinculado) |
| `medicos` | médicos (nome, especialidade, CRM, ativo) |
| `clientes` | cadastro único da clínica (nome, telefone, CPF) |
| `consultas` | consultas (médico, cliente, início, fim, status, observação) |
| `bloqueios` | feriados, recessos e férias (período, motivo, médico opcional) |

As tabelas são criadas pelo `criar_admin.py` (`create_all`). Status de consulta: `agendada`, `realizada`, `faltou`, `cancelada`.

> `create_all` não altera tabelas que já existem. Para evoluir o banco em produção, o próximo passo é adotar migrações (Alembic).

## Como rodar

### 1. Variáveis de ambiente

```
copy .env.example .env      # Linux/Mac: cp .env.example .env
```

Preencha o `.env`:

| Variável | Descrição |
|---|---|
| `DATABASE_URL` | conexão com o MySQL, ex.: `mysql+pymysql://agenda:SENHA@127.0.0.1:3306/agenda?charset=utf8mb4` |
| `JWT_SECRET_KEY` | mínimo 32 caracteres. Gere com `python -c "import secrets; print(secrets.token_hex(32))"` |
| `MYSQL_PASSWORD` | senha do usuário `agenda`, usada pelo Docker Compose (use letras e números) |
| `CORS_ORIGINS` | endereços permitidos de um front chamando a API direto do navegador (opcional) |
| `ALMOCO_INICIO` / `ALMOCO_FIM` | horário de almoço; deixe vazios para desativar |

Nunca envie o `.env` para o GitHub (ele já está no `.gitignore`).

### 2. Banco de dados com Docker

O banco roda em um container MySQL, então não é preciso instalar o MySQL no computador. O Docker Desktop precisa estar aberto.

Na pasta que contém o `docker-compose.yml`:

```
docker compose up -d db
docker compose ps          # aguarde o db ficar "healthy"
```

Para a API rodar **fora** do Docker (ex.: pelo PyCharm), o serviço `db` precisa publicar a porta no seu computador. No `docker-compose.yml`, dentro de `db`, acrescente:

```yaml
    ports:
      - "127.0.0.1:3306:3306"
```

Os dados ficam no volume `dados`, então sobrevivem a `docker compose stop` e `docker compose down`. Só `docker compose down -v` apaga o banco.

Comandos úteis:

| Ação | Comando |
|---|---|
| Parar | `docker compose stop` |
| Ligar de novo | `docker compose start` |
| Ver log do banco | `docker compose logs db` |
| Entrar no MySQL | `docker compose exec db mysql -u agenda -p agenda` |

### 3. API (Python)

```
python -m venv .venv
.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
python criar_admin.py           # cria as tabelas e o primeiro administrador
python app.py                   # API em http://127.0.0.1:5000
```

### 4. API também no Docker (opcional)

```
docker compose up -d --build
docker compose exec api python criar_admin.py
```

## Rotas

Todas, exceto `/login`, exigem o cabeçalho `Authorization: Bearer <token>`.

| Rota | Método | Quem acessa |
|---|---|---|
| `/login` | POST | público |
| `/me` | GET | todos |
| `/usuarios` | GET, POST | admin |
| `/usuarios/<id>` | PUT | admin |
| `/medicos` | GET | todos (médico vê só ele) |
| `/medicos` | POST | admin, secretaria |
| `/medicos/<id>` | PUT | admin, secretaria |
| `/medicos/<id>/horarios?data=AAAA-MM-DD&duracao=30` | GET | todos (médico só o próprio) |
| `/clientes` | GET, POST | todos |
| `/clientes/<id>` | GET, PUT | todos |
| `/consultas` | GET, POST | todos (médico só a própria agenda) |
| `/consultas/<id>` | GET, PUT | todos (médico só a própria agenda) |
| `/bloqueios` | GET | todos |
| `/bloqueios` | POST | admin, secretaria |
| `/bloqueios/<id>` | DELETE | admin, secretaria |

Convenções:
- Datas no formato `AAAA-MM-DDTHH:MM`, horário de Brasília.
- Erros voltam como `{"error": "mensagem"}` com o código HTTP adequado (400, 401, 403, 404, 409).
- Cancelar uma consulta: `PUT /consultas/<id>` com `{"status": "cancelada"}`.
- Feriado: bloqueio sem `medico_id`. Férias: bloqueio com `medico_id`.

Exemplo de login:

```json
POST /login
{ "email": "admin@exemplo.com", "senha": "sua_senha" }
```

Exemplo de nova consulta (sem `fim`, dura 30 minutos):

```json
POST /consultas
{ "medico_id": 1, "cliente_id": 1, "inicio": "2027-01-11T09:00" }
```

Se o médico já tem consulta no horário, a API responde `409` com a mensagem do conflito.

## Segurança

- Senhas guardadas com hash; segredos apenas em variáveis de ambiente
- JWT com expiração e controle de acesso por papel em cada rota
- Validação de entrada e tamanho máximo de requisição
- Erros inesperados retornam mensagem genérica (sem vazar detalhes internos)

## Pendências antes de ir para produção

- Limite de tentativas no `/login`
- Backup automático do banco
- Migrações com Alembic
- HTTPS (Render, Vercel e similares já fornecem)
- Banco MySQL gerenciado na nuvem (o container local serve para desenvolvimento)

## Autor

Vinícius — [github.com/vinicincosta](https://github.com/vinicincosta)
