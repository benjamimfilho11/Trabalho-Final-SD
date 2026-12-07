
from decimal import Decimal, InvalidOperation

import api
import display


# ============================================================
# RESILIENTSHOP - APLICACAO DE TERMINAL
# Interface principal do sistema distribuído
# ============================================================


# ============================================================
# ENTRADA E VALIDACAO DE DADOS
# ============================================================

def read_integer(message: str, minimum: int = 1):

    while True:

        value = input(message).strip()

        try:

            number = int(value)

            if number < minimum:
                print(f"Informe um número maior ou igual a {minimum}.")
                continue

            return number

        except ValueError:

            print("Entrada inválida. Digite um número inteiro.")


def read_price(message: str):

    while True:

        value = input(message).strip().replace(",", ".")

        try:

            price = Decimal(value)

            if not price.is_finite() or price <= 0:
                print("O preço deve ser maior que zero.")
                continue

            if price.as_tuple().exponent < -2:
                print("Informe no máximo duas casas decimais.")
                continue

            return str(price)

        except InvalidOperation:

            print("Preço inválido. Exemplo: 129.90")


def pause():

    input("\nPressione ENTER para continuar...")


# ============================================================
# OPERACOES COM PRODUTOS
# ============================================================

def list_products():

    products = api.list_products()

    display.show_products(products)


def consult_product():

    product_id = read_integer("Informe o ID do produto: ")

    product = api.get_product(product_id)

    display.show_product(product)


def register_product():

    display.show_title("CADASTRO DE PRODUTO")

    name = input("Nome: ").strip()

    if len(name) < 2:
        display.show_error("O nome deve possuir pelo menos 2 caracteres.")
        return

    description = input("Descrição: ").strip()

    price = read_price("Preço (R$): ")

    stock = read_integer(
        "Quantidade em estoque: ",
        minimum=0
    )

    product = api.create_product({
        "name": name,
        "description": description,
        "price": price,
        "stock": stock
    })

    display.show_success("Produto cadastrado!")

    display.show_product(product)


# ============================================================
# OPERACOES COM PEDIDOS
# ============================================================

def register_order():

    display.show_title("REALIZAR PEDIDO")

    print("Primeiro, consulte os produtos disponíveis.\n")

    products = api.list_products()

    display.show_products(products)

    if not products:
        return

    product_id = read_integer(
        "\nID do produto desejado: "
    )

    quantity = read_integer(
        "Quantidade desejada: "
    )

    print("\nSimulação de pagamento:")
    print("1 - Aprovar pagamento")
    print("2 - Simular pagamento recusado")

    payment_option = input("Escolha: ").strip()

    if payment_option not in ("1", "2"):
        display.show_error("Opção inválida.")
        return

    simulate_failure = payment_option == "2"

    try:

        order = api.create_order(
            product_id=product_id,
            quantity=quantity,
            simulate_payment_failure=simulate_failure
        )

        display.show_success("Pedido processado com sucesso!")

        display.show_title("RESUMO DO PEDIDO")

        display.show_value("Pedido", f"#{order['id']}")
        display.show_value("Produto", order["product_id"])
        display.show_value("Quantidade", order["quantity"])
        display.show_value(
            "Total",
            display.format_money(order["total"])
        )
        display.show_value("Status", order["status"])

        if order.get("notification_status") == "failed":
            display.show_message(
                "Pedido confirmado, mas o serviço de notificações "
                "está indisponível. O aviso não foi registrado."
            )

    except api.APIError as error:

        if error.status_code == 402:

            display.show_error(
                "Pagamento recusado. Consulte os pedidos "
                "e pagamentos para verificar o resultado."
            )

        else:
            raise


def list_orders():

    orders = api.list_orders()

    display.show_orders(orders)


# ============================================================
# OPERACOES COM PAGAMENTOS
# ============================================================

def list_payments():

    payments = api.list_payments()

    display.show_payments(payments)


# ============================================================
# OPERACOES COM NOTIFICACOES
# ============================================================

def list_notifications():

    notifications = api.list_notifications()

    display.show_notifications(notifications)


# ============================================================
# VERIFICACAO DE DISPONIBILIDADE
# ============================================================

def verify_services():

    results = api.check_all_services()

    display.show_services(results)


# ============================================================
# EXECUCAO PRINCIPAL
# ============================================================

def main():

    while True:

        display.show_header()

        option = display.show_menu()

        try:

            if option == "1":

                list_products()

            elif option == "2":

                consult_product()

            elif option == "3":

                register_product()

            elif option == "4":

                register_order()

            elif option == "5":

                list_orders()

            elif option == "6":

                list_payments()

            elif option == "7":

                list_notifications()

            elif option == "8":

                verify_services()

            elif option == "0":

                print("\nEncerrando a ResilientShop...")
                print("Obrigado por utilizar nosso sistema!\n")

                break

            else:

                display.show_error("Opção inválida.")

        except api.APIError as error:

            display.show_error(error.message)

            if error.status_code:
                print(f"Código HTTP: {error.status_code}")

        except KeyboardInterrupt:

            print("\n\nOperação interrompida pelo usuário.")

            break

        except Exception as error:

            display.show_error(
                f"Não foi possível concluir a operação: {error}"
            )

        pause()


if __name__ == "__main__":
    main()
