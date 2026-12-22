// Palavra-passe: mostrar/esconder e confirmação.
// Lembrar a escolha só enquanto o separador estiver aberto (sessionStorage).
const CHAVE = "mostrar-palavra-passe";

function lerPreferencia() {
  try {
    return sessionStorage.getItem(CHAVE) === "1";
  } catch {
    return false;                     // storage bloqueado: fica escondido
  }
}

function guardarPreferencia(mostrar) {
  try {
    sessionStorage.setItem(CHAVE, mostrar ? "1" : "0");
  } catch {
    // sem storage, apenas não se lembra
  }
}

// Botões "mostrar palavra-passe": alternam o campo entre password e text.
document.querySelectorAll(".ver-pass").forEach((botao) => {
  const campo = document.getElementById(botao.getAttribute("aria-controls"));
  botao.hidden = false;

  const aplicar = (mostrar) => {
    campo.type = mostrar ? "text" : "password";
    botao.setAttribute("aria-pressed", mostrar);
    botao.setAttribute("aria-label",
      mostrar ? "Esconder palavra-passe" : "Mostrar palavra-passe");
  };

  aplicar(lerPreferencia());           // ao carregar a página

  botao.addEventListener("click", () => {
    const mostrar = campo.type === "password";
    guardarPreferencia(mostrar);
    aplicar(mostrar);
  });
});

// Confirmação: o browser só deixa submeter se as duas palavras-passe coincidirem.
const nova = document.getElementById("nova");
const confirmacao = document.getElementById("confirmacao");

if (nova && confirmacao) {
  const verificar = () => {
    confirmacao.setCustomValidity(
      confirmacao.value === nova.value ? "" : "As palavras-passe não coincidem."
    );
  };
  nova.addEventListener("input", verificar);
  confirmacao.addEventListener("input", verificar);
}

