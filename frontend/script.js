// ==========================================
// RESILIENTSHOP
// Comunicação com o backend e interação
// ==========================================

// ==========================================
// CONFIGURAÇÕES
// ==========================================

const API_URL = "http://localhost:8000/api";

const products_container = document.getElementById("products-container");
const product_select = document.getElementById("product-id");
const quantity_input = document.getElementById("quantity");
const order_form = document.getElementById("order-form");
const catalog_message = document.getElementById("catalog-message");
const product_count = document.getElementById("product-count");
const order_feedback = document.getElementById("order-feedback");
const orders_container = document.getElementById("orders-container");
const submit_button = document.getElementById("submit-order");

let products_cache = [];

// ==========================================
// REQUISIÇÕES HTTP
// ==========================================

async function api_request(endpoint, options = {}) {

    const response = await fetch(
        `${API_URL}${endpoint}`,
        {
            ...options,
            headers: {
                "Content-Type": "application/json",
                ...options.headers
            }
        }
    );

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            data.detail || `Não foi possível concluir a requisição (${response.status}).`
        );
    }

    return data;
}

// ==========================================
// FUNÇÕES AUXILIARES
// ==========================================

function format_currency(value) {
    return Number(value).toLocaleString(
        "pt-BR",
        {
            style: "currency",
            currency: "BRL"
        }
    );
}

function create_element(tag, class_name, content = "") {
    const element = document.createElement(tag);
    element.className = class_name;
    element.textContent = content;
    return element;
}

function show_feedback(element, message, type = "") {
    element.textContent = message;
    element.className = `feedback ${type}`;
}

function update_purchase_button() {
    const product_id = Number(product_select.value);

    const product = products_cache.find(
        item => item.id === product_id
    );

    submit_button.disabled = !product || product.stock <= 0;
}

function get_order_status_label(status) {
    const labels = {
        processing: "Em processamento",
        confirmed: "Confirmado",
        payment_failed: "Pagamento recusado",
        payment_error: "Erro no pagamento",
        compensation_pending: "Ajuste pendente",
        payment_unknown: "Pagamento em análise"
    };

    return labels[status] || status;
}

// ==========================================
// CATÁLOGO
// ==========================================

async function load_products() {

    products_container.replaceChildren();

    product_select.disabled = true;
    submit_button.disabled = true;

    catalog_message.className = "feedback";
    catalog_message.textContent = "Carregando produtos...";

    product_count.textContent = "Carregando catálogo...";

    try {
        const products = await api_request("/products/products");

        products_cache = products;

        products_container.replaceChildren();
        product_select.replaceChildren();

        product_count.textContent =
            `${products.length} produto(s) disponível(is)`;

        const initial_option = document.createElement("option");
        initial_option.value = "";
        initial_option.textContent = "Selecione um produto";
        initial_option.disabled = true;
        initial_option.selected = true;

        product_select.appendChild(initial_option);

        if (products.length === 0) {

            products_container.appendChild(
                create_element(
                    "div",
                    "empty-catalog",
                    "Ainda não há produtos cadastrados."
                )
            );

            catalog_message.textContent = "Nenhum produto encontrado no catálogo.";
            return;
        }

        products.forEach((product, index) => {

            const card = create_element("article", "product-card");

            const product_index = create_element(
                "span",
                "product-index",
                `RS / ${String(index + 1).padStart(3, "0")}`
            );

            const name = create_element("h3", "", product.name);

            const description = create_element(
                "p",
                "product-description",
                product.description || "Produto disponível em nosso catálogo."
            );

            const price = create_element(
                "p",
                "product-price",
                format_currency(product.price)
            );

            const stock = create_element(
                "p",
                "product-stock",
                product.stock > 0
                    ? `${product.stock} unidade(s) em estoque`
                    : "Sem estoque no momento"
            );

            const button = create_element(
                "button",
                "product-action",
                product.stock > 0
                    ? "Selecionar"
                    : "Indisponível"
            );

            button.type = "button";
            button.disabled = product.stock <= 0;

            button.addEventListener("click", () => {
                product_select.value = String(product.id);
                update_purchase_button();

                document.getElementById("comprar").scrollIntoView({
                    behavior: "smooth"
                });

                quantity_input.focus();
            });

            card.append(
                product_index,
                name,
                description,
                price,
                stock,
                button
            );

            products_container.appendChild(card);

            const option = document.createElement("option");
            option.value = product.id;
            option.textContent =
                `${product.name} — ${format_currency(product.price)}`;

            product_select.appendChild(option);
        });

        product_select.disabled = false;
        catalog_message.textContent = "Catálogo atualizado.";

    } catch (error) {

        products_cache = [];

        product_count.textContent = "Catálogo indisponível";

        catalog_message.className = "feedback error";
        catalog_message.textContent =
            "Não conseguimos carregar os produtos agora.";

        products_container.appendChild(
            create_element(
                "div",
                "empty-catalog",
                "Verifique se o backend está em execução e tente novamente."
            )
        );
    }
}

// ==========================================
// PEDIDO
// ==========================================

product_select.addEventListener("change", update_purchase_button);

order_form.addEventListener("submit", async event => {

    event.preventDefault();

    const product_id = Number(product_select.value);
    const quantity = Number(quantity_input.value);
    const simulate_failure = document.getElementById("simulate-failure").checked;

    const product = products_cache.find(
        item => item.id === product_id
    );

    if (!product) {
        show_feedback(
            order_feedback,
            "Selecione um produto válido.",
            "error"
        );
        return;
    }

    if (!Number.isInteger(quantity) || quantity <= 0) {
        show_feedback(
            order_feedback,
            "Informe uma quantidade válida.",
            "error"
        );
        return;
    }

    if (quantity > product.stock) {
        show_feedback(
            order_feedback,
            `Quantidade indisponível. Estoque atual: ${product.stock}.`,
            "error"
        );
        return;
    }

    submit_button.disabled = true;
    submit_button.textContent = "Enviando pedido...";

    show_feedback(
        order_feedback,
        "Estamos registrando seu pedido..."
    );

    try {

        const order = await api_request(
            "/orders/orders",
            {
                method: "POST",
                body: JSON.stringify({
                    product_id: product_id,
                    quantity: quantity,
                    simulate_payment_failure: simulate_failure
                })
            }
        );

        show_feedback(
            order_feedback,
            `Pedido #${order.id} registrado com sucesso.`,
            "success"
        );

        order_form.reset();

        await load_products();
        await load_orders();

    } catch (error) {

        show_feedback(
            order_feedback,
            error.message || "Não foi possível concluir o pedido.",
            "error"
        );

        await load_products();
        await load_orders();

    } finally {

        submit_button.textContent = "Finalizar pedido";
        update_purchase_button();
    }
});

// ==========================================
// HISTÓRICO DE PEDIDOS
// ==========================================

async function load_orders() {

    orders_container.replaceChildren();

    orders_container.appendChild(
        create_element(
            "p",
            "empty-state",
            "Carregando pedidos..."
        )
    );

    try {

        const orders = await api_request("/orders/orders");

        orders_container.replaceChildren();

        if (orders.length === 0) {
            orders_container.appendChild(
                create_element(
                    "p",
                    "empty-state",
                    "Ainda não há pedidos registrados."
                )
            );
            return;
        }

        orders.forEach(order => {

            const card = create_element("article", "order-card");

            const information = create_element(
                "div",
                "order-information"
            );

            const title = create_element(
                "h3",
                "",
                `Pedido #${order.id}`
            );

            const product = products_cache.find(
                item => item.id === order.product_id
            );

            const product_name = product
                ? product.name
                : `Produto #${order.product_id}`;

            const details = create_element(
                "p",
                "",
                `${product_name} • ${order.quantity} unidade(s)`
            );

            const total = create_element(
                "p",
                "",
                `Total: ${format_currency(order.total)}`
            );

            information.append(title, details, total);

            const status = create_element(
                "span",
                `order-status ${order.status}`,
                get_order_status_label(order.status)
            );

            card.append(information, status);
            orders_container.appendChild(card);
        });

    } catch (error) {

        orders_container.replaceChildren();

        orders_container.appendChild(
            create_element(
                "p",
                "empty-state",
                "Não conseguimos carregar os pedidos agora."
            )
        );
    }
}

// ==========================================
// BOTÕES DE ATUALIZAÇÃO
// ==========================================

document.getElementById("refresh-products")
    .addEventListener("click", load_products);

document.getElementById("refresh-orders")
    .addEventListener("click", load_orders);

// ==========================================
// MENU MOBILE
// ==========================================

const menu_toggle = document.getElementById("menu-toggle");
const navigation = document.querySelector(".navigation");

menu_toggle.addEventListener("click", () => {

    const is_open = navigation.classList.toggle("open");

    menu_toggle.setAttribute(
        "aria-expanded",
        String(is_open)
    );
});

navigation.querySelectorAll("a").forEach(link => {
    link.addEventListener("click", () => {
        navigation.classList.remove("open");
        menu_toggle.setAttribute("aria-expanded", "false");
    });
});

// ==========================================
// INICIALIZAÇÃO
// ==========================================

async function initialize_application() {
    await load_products();
    await load_orders();
}

initialize_application();