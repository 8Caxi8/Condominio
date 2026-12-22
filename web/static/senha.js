// Botões "mostrar palavra-passe": alternam o campo entre password e text.
document.querySelectorAll(".ver-pass").forEach((botao) => {
  const campo = document.getElementById(botao.getAttribute("aria-controls"));
  botao.hidden = false;                       // com JS, o botão aparece

  botao.addEventListener("click", () => {
    const mostrar = campo.type === "password";
    campo.type = mostrar ? "text" : "password";
    botao.setAttribute("aria-pressed", mostrar);
    botao.setAttribute("aria-label",
      mostrar ? "Esconder palavra-passe" : "Mostrar palavra-passe");
  });
});
