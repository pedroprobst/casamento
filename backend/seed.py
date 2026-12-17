from sqlalchemy.orm import Session

from backend.models import Message, Present


INITIAL_PRESENTS = [
    {
        "title": "Jogo de Jantar em Porcelana Creme",
        "description": "Conjunto completo de 24 peças em porcelana artesanal para receber amigos e família nos nossos primeiros jantares.",
        "category": "Casa Nova",
        "price": 320.00,
        "image_url": "/assets/gift-casa-jantar.svg",
        "always_available": False,
    },
    {
        "title": "Cafeteira Espresso Italiana",
        "description": "Para começar todas as nossas manhãs de domingo com café fresco e conversa boa na varanda.",
        "category": "Casa Nova",
        "price": 480.00,
        "image_url": "/assets/gift-casa-cafe.svg",
        "always_available": False,
    },
    {
        "title": "Jogo de Lençol 400 Fios Algodão Egípcio",
        "description": "Conforto e maciez em tons off-white para transformar o nosso quarto em um refúgio.",
        "category": "Casa Nova",
        "price": 390.00,
        "image_url": "/assets/gift-casa-enxoval.svg",
        "always_available": False,
    },
    {
        "title": "Air Fryer Inox Família",
        "description": "Praticidade garantida para os jantares rápidos da semana sem perder o sabor.",
        "category": "Casa Nova",
        "price": 450.00,
        "image_url": "/assets/gift-casa-cozinha.svg",
        "always_available": False,
    },
    {
        "title": "Cota Passagens da Lua de Mel",
        "description": "Ajude a levar Evelyn & Ramon para curtir os primeiros dias de casados com o pé na areia.",
        "category": "Lua de Mel",
        "price": 650.00,
        "image_url": "/assets/gift-lua-voo.svg",
        "always_available": True,
    },
    {
        "title": "Diária em Bangalô à Beira-Mar",
        "description": "Uma noite inesquecível com vista para o mar e café da manhã servido na varanda.",
        "category": "Lua de Mel",
        "price": 780.00,
        "image_url": "/assets/gift-lua-hotel.svg",
        "always_available": True,
    },
    {
        "title": "Passeio de Lancha ao Pôr do Sol",
        "description": "Navegação privativa pelas enseadas mais bonitas da viagem com brinde ao entardecer.",
        "category": "Lua de Mel",
        "price": 420.00,
        "image_url": "/assets/gift-lua-barco.svg",
        "always_available": True,
    },
    {
        "title": "Jantar Romântico à Luz de Velas",
        "description": "Menu degustação especial em um restaurante inesquecível durante a lua de mel.",
        "category": "Experiências",
        "price": 290.00,
        "image_url": "/assets/gift-exp-jantar.svg",
        "always_available": True,
    },
    {
        "title": "Dia de Spa para o Casal",
        "description": "Massagem relaxante pós-casamento para recarregar as energias depois de tanta pista de dança.",
        "category": "Experiências",
        "price": 350.00,
        "image_url": "/assets/gift-exp-spa.svg",
        "always_available": True,
    },
    {
        "title": "Degustação de Vinhos & Queijos",
        "description": "Uma experiência gastronômica guiada para celebrarmos juntos novas histórias.",
        "category": "Experiências",
        "price": 240.00,
        "image_url": "/assets/gift-exp-vinho.svg",
        "always_available": True,
    },
    {
        "title": "Taxa de Paciência do Ramon no Shopping",
        "description": "Cota oficial para garantir sorrisos, café e bom humor durante todas as compras da casa nova.",
        "category": "Cotas Divertidas",
        "price": 120.00,
        "image_url": "/assets/gift-div-paciencia.svg",
        "always_available": True,
    },
    {
        "title": "Fundo Emergencial da Pizza de Domingo",
        "description": "Porque todo casamento feliz precisa de uma reserva estratégica para não lavar louça no domingo à noite.",
        "category": "Cotas Divertidas",
        "price": 150.00,
        "image_url": "/assets/gift-div-pizza.svg",
        "always_available": True,
    },
]

INITIAL_MESSAGES = [
    {
        "author_name": "Família Campos",
        "content": "Que alegria celebrar o amor de vocês dois! Desejamos uma vida inteira de cumplicidade, risadas e bênçãos.",
        "source": "mural",
        "is_visible": True,
    },
    {
        "author_name": "Padrinhos & Madrinhas",
        "content": "Contando os dias para ver Evelyn e Ramon dizendo sim! Preparem os lencinhos e o sapato confortável para a festa.",
        "source": "mural",
        "is_visible": True,
    },
]


def seed_database(db: Session) -> None:
    """Popula presentes e recados iniciais caso o banco esteja vazio."""
    if db.query(Present).count() == 0:
        for item in INITIAL_PRESENTS:
            db.add(Present(**item))
        db.commit()

    if db.query(Message).count() == 0:
        for msg in INITIAL_MESSAGES:
            db.add(Message(**msg))
        db.commit()
