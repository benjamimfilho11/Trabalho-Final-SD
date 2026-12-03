
from decimal import Decimal


# ============================================================
# RESILIENTSHOP - DISPLAY
# Exibição dos dados no terminal
# ============================================================

WIDTH = 68


def show_header():

    print("\n" + "=" * WIDTH)
    print(" " * 22 + "RESILIENTSHOP")
    print(" " * 15 + "SISTEMA DISTRIBUIDO")
    print("=" * WIDTH)


def show_title(title: str):

    print("\n" + "-" * WIDTH)
    print(f" {title}")
    print("-" * WIDTH)


def show_message(message: str):

    print(f"\n[INFO] {message}")


def show_success(message: str):

    print(f"\n[SUCESSO] {message}")


def show_error(message: str):

    print(f"\n[ERRO] {message}")


def show_value(label: str, value):

    print(f"{label:<22}: {value}")


def format_money(value):

    amount = Decimal(str(value))

    return f"R$ {amount:,.2f}".replace(
        ",",
        "X"
    ).replace(
        ".",
        ","
    ).replace(
        "X",
        "."
    )


# ============================================================
# MENU PRINCIPAL
# ============================================================

def show_menu():

    print("""
 [1] Listar produtos
 [2] Consultar produto
 [3] Cadastrar produto

 [4] Realizar pedido
 [5] Consultar pedidos

 [6] Consultar pagamentos
 [7] Consultar notificações

 [8] Verificar disponibilidade dos serviços

 [0] Sair
""")

    return input(" Escolha uma opção: ").strip()


# ============================================================
# PRODUTOS
# ============================================================

def show_products(products):

    show_title("CATALOGO DE PRODUTOS")

    if not products:
        show_message("Nenhum produto cadastrado.")
        return

    for product in products:

        print(f"""
 ID          : {product['id']}
 Produto     : {product['name']}
 Descrição   : {product['description']}
 Preço       : {format_money(product['price'])}
 Estoque     : {product['stock']}
 """)

        print("-" * WIDTH)


def show_product(product):

    show_title("DETALHES DO PRODUTO")

    show_value("ID", product["id"])
    show_value("Nome", product["name"])
    show_value("Descrição", product["description"])
    show_value("Preço", format_money(product["price"]))
    show_value("Estoque", product["stock"])


# ============================================================
# PEDIDOS
# ============================================================

def show_orders(orders):

    show_title("PEDIDOS REALIZADOS")

    if not orders:
        show_message("Nenhum pedido encontrado.")
        return

    for order in orders:

        print(f"""
 Pedido      : #{order['id']}
 Produto ID  : {order['product_id']}
 Quantidade  : {order['quantity']}
 Total       : {format_money(order['total'])}
 Status      : {order['status']}
 """)

        print("-" * WIDTH)


# ============================================================
# PAGAMENTOS
# ============================================================

def show_payments(payments):

    show_title("PAGAMENTOS")

    if not payments:
        show_message("Nenhum pagamento encontrado.")
        return

    for payment in payments:

        print(f"""
 Pagamento   : #{payment['id']}
 Pedido      : #{payment['order_id']}
 Valor       : {format_money(payment['amount'])}
 Status      : {payment['status']}
 """)

        print("-" * WIDTH)


# ============================================================
# NOTIFICAÇÕES
# ============================================================

def show_notifications(notifications):

    show_title("NOTIFICACOES")

    if not notifications:
        show_message("Nenhuma notificação encontrada.")
        return

    for notification in notifications:

        print(f"""
 Notificação : #{notification['id']}
 Pedido      : #{notification['order_id']}
 Mensagem    : {notification['message']}
 Status      : {notification['status']}
 """)

        print("-" * WIDTH)


# ============================================================
# DISPONIBILIDADE DOS MICROSSERVIÇOS
# ============================================================

def show_services(results):

    show_title("DISPONIBILIDADE DOS SERVICOS")

    for service, result in results.items():

        if result["available"]:

            print(f"[ONLINE]  {service.upper()}")

        else:

            print(f"[OFFLINE] {service.upper()}")
            print(f"          {result['error']}")

    print("-" * WIDTH)
