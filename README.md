# Site de Casamento — Evelyn & Ramon

Aplicação web completa, responsiva (mobile-first) e pronta para produção inspirada no Casar.com, com **Pix via API do Mercado Pago** como método exclusivo de pagamento na Lista de Presentes.

## Estrutura do Projeto

```text
casal/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── backend/
│   ├── __init__.py
│   ├── database.py       # Conexão PostgreSQL (com fallback automático para SQLite local)
│   ├── main.py           # Rotas FastAPI, webhook Mercado Pago, admin e arquivos estáticos
│   ├── models.py         # Tabelas: presents, orders, rsvps, messages
│   ├── pix_service.py    # Integração oficial Mercado Pago Pix + PIX_MOCK_MODE
│   ├── schemas.py        # Schemas Pydantic de entrada e saída
│   └── seed.py           # Seed automático dos 12 presentes iniciais e recados
└── frontend/
    ├── index.html        # Página principal (Hero, História, Grande Dia, Presentes, RSVP, Mural)
    ├── admin.html        # Painel Administrativo protegido por senha
    ├── assets/           # Ilustrações e placeholders da galeria e presentes
    ├── css/
    │   └── style.css     # Identidade visual creme, oliva/sálvia e dourado fosco
    └── js/
        ├── app.js        # Configuração da data, contagem regressiva, presentes, RSVP e mural
        ├── pix.js        # Modal Pix, QR Code, Copia e Cola e polling de confirmação
        └── admin.js      # Dashboard admin, exportação CSV e gestão de catálogo/recados
```

---

## Como Rodar Localmente

### 1. Pré-requisitos
- Python 3.10 ou superior
- (Opcional) PostgreSQL local — caso `DATABASE_URL` não seja configurada no `.env`, a aplicação cria e utiliza automaticamente o banco SQLite `casal.db` na raiz do projeto.

### 2. Criar ambiente virtual e instalar dependências

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configurar variáveis de ambiente

Copie `.env.example` para `.env`:

```bash
cp .env.example .env
```

Para testes rápidos locais sem conta Mercado Pago:
- Deixe `DATABASE_URL` vazio ou comentado para usar SQLite (`casal.db`).
- Mantenha `PIX_MOCK_MODE=true`.
- Defina `ADMIN_PASSWORD` (padrão no exemplo: `evelynramon2026`).

### 4. Iniciar a aplicação

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Acesse no navegador:
- **Site dos Noivos:** http://localhost:8000
- **Painel Administrativo:** http://localhost:8000/admin.html
- **Documentação interativa da API:** http://localhost:8000/docs

### 5. Personalizar Data, Local e Fotos
- **Data do casamento e contagem regressiva:** edite a constante `WEDDING_CONFIG` no topo de `frontend/js/app.js` e o texto exibido em `frontend/index.html`.
- **Fotos do casal:** substitua os arquivos em `frontend/assets/couple-hero.svg` e `gallery-1.svg`..`gallery-4.svg` pelas fotos reais (ou atualize os caminhos no `index.html`).

---

## Como Integrar com o Mercado Pago (Produção) e Configurar o Webhook

### 1. Obter credenciais no Mercado Pago Developers
1. Acesse [Mercado Pago Developers](https://www.mercadopago.com.br/developers) com a conta que receberá os valores via Pix.
2. Crie uma aplicação (tipo **Pagamentos Online / Checkout Transparente**).
3. Em **Credenciais de Produção**, copie o **Access Token** (`APP_USR-...`) e defina em `MP_ACCESS_TOKEN`.
4. Garanta que exista uma **Chave Pix** cadastrada e ativa na conta Mercado Pago recebedora.

### 2. Deploy em Produção (Render ou Railway)

#### Opção A: Render
1. Crie um banco **PostgreSQL** no Render e copie a **Internal/External Database URL**.
2. Crie um **Web Service** apontando para este repositório:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
3. Configure as variáveis de ambiente no Render:
   - `DATABASE_URL`: URL do PostgreSQL criado
   - `MP_ACCESS_TOKEN`: seu Access Token de produção do Mercado Pago
   - `MP_WEBHOOK_SECRET`: assinatura secreta do webhook gerada no painel do Mercado Pago
   - `APP_BASE_URL`: URL pública do seu app (ex.: `https://evelyn-e-ramon.onrender.com`)
   - `ADMIN_PASSWORD`: uma senha forte para Evelyn & Ramon
   - `PIX_MOCK_MODE`: `false`

#### Opção B: Railway
1. Crie um novo projeto no Railway, adicione o serviço **PostgreSQL** e conecte seu repositório.
2. Defina o comando de inicialização:
   `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
3. Configure as mesmas variáveis de ambiente (`DATABASE_URL` é preenchida ao vincular o Postgres, além de `MP_ACCESS_TOKEN`, `MP_WEBHOOK_SECRET`, `APP_BASE_URL`, `ADMIN_PASSWORD` e `PIX_MOCK_MODE=false`).

### 3. Cadastrar a URL do Webhook no Painel do Mercado Pago
1. No painel da sua aplicação em **Mercado Pago Developers**, acesse **Webhooks** (ou *Notificações*).
2. No campo **URL de produção**, informe:
   ```text
   https://SEU-DOMINIO.com/api/webhooks/mercadopago
   ```
3. Marque o evento **`Pagamentos` (`payment`)**.
4. Salve e copie a **Assinatura secreta** exibida pelo Mercado Pago para a variável `MP_WEBHOOK_SECRET` do seu servidor.
5. Utilize o botão **Simular notificação** no painel do Mercado Pago para validar que a rota responde com HTTP `200 OK`.

> **Importante:** Quando o pagamento Pix é aprovado pelo convidado, o Mercado Pago dispara o webhook para `POST /api/webhooks/mercadopago`. O back-end consulta o pagamento diretamente na API do Mercado Pago para validar o status `approved`, atualiza o pedido para `pago` no PostgreSQL e publica automaticamente a mensagem do convidado (caso autorizada) no Mural de Recados. Enquanto isso, o modal aberto no celular do convidado consulta `GET /api/pix/status/{pedido_id}` a cada 5 segundos e exibe a tela de agradecimento automaticamente.
