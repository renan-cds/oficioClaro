# Revisão de UX/UI — plano para acerto com o mock

O mock em `docs/design/mobile-mock.jpg` é a referência visual. O código atual é um **protótipo funcional** — não pixel-perfect.

## Problemas já identificados

- Emojis no header (aspecto amador vs. mock 3D).
- Desktop e mobile com tokens incompletos (sombra, raio, hierarquia tipográfica).
- Modo GitHub Pages: sem API → PDF e busca “estranhas”.
- `id="char-count"` duplicado no mobile (contador pode falhar).
- Tela “Consulta” mobile sem viewer PDF embutido (só trecho texto).

## Fase 1 — Consistência visual (1 PR)

- [ ] Logo “OC” em SVG/CSS (sem emoji).
- [ ] Design tokens únicos em `css/tokens.css` (cor, raio, sombra, espaçamento).
- [ ] Tipografia só **Plus Jakarta Sans**; remover Fraunces residual.
- [ ] Botões primário/secundário iguais ao mock (roxo, largura total no mobile).
- [ ] Cards de resultado: título, chips, trecho, ações alinhados ao frame 4 do mock.

## Fase 2 — Fluxo mobile (1 PR)

- [ ] Telas 1–5 com transição e estado vazio/erro.
- [ ] Buscas recentes com confirmação ao tocar.
- [ ] Processamento: checklist + ícone (não só lista).
- [ ] Consulta: iframe PDF quando `pdf_mirrored === true`, senão aviso + link portal.

## Fase 3 — Desktop (1 PR)

- [ ] Grid 2 colunas resultados em ≥900px.
- [ ] Hero espelhando mock (ilustração ou asset estático exportado do Figma).
- [ ] Link claro “Versão mobile” / “Instalar PWA” (opcional).

## Fase 4 — Qualidade

- [ ] `npm`/manual: checklist contraste WCAG AA.
- [ ] Teste manual 3 golden cases + screenshot em `docs/design/`.
- [ ] Lighthouse performance na VPS BR.

## Critério de sucesso

Usuário em **São Paulo/Bauru** com API na VPS BR:

1. Busca &lt; 1 s (modo `fast`).  
2. “Baixar PDF” funciona para documentos espelhados.  
3. Visual “apresentável” lado a lado com o mock (sem vergonha em demo).

## Quem faz o quê

| Item | Responsável sugerido |
|------|---------------------|
| Tokens + HTML/CSS | Dev front ou agente |
| PDF espelhado + harvest | Dev back / infra |
| Hospedagem VPS BR | Você (conta + domínio) |
| Aprovação visual final | Você contra `mobile-mock.jpg` |