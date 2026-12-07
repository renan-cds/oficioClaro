# Revisão de UX/UI — plano para acerto com o mock

O mock em `docs/design/mobile-mock.jpg` é a referência visual. O código atual é um **protótipo funcional** — não pixel-perfect.

## Problemas já identificados

- Modo GitHub Pages: sem API → sem `/api/locate` (sem paridade PMB); busca só no JSON estático.
- Protocolo na app Fly: `search.js` roteia `\d{5,}` para `/api/locate` — cards com PDF oficial PMB.
- Pixel-perfect vs. mock 3D ainda pendente (hero/ilustração).

## Fase 1 — Consistência visual (1 PR)

- [x] Logo “OC” em CSS (sem emoji).
- [x] Design tokens em `css/tokens.css`.
- [x] Tipografia só **Plus Jakarta Sans**.
- [x] Botões primário + secundário; cards com ações.
- [ ] Ajuste fino pixel-perfect contra mock (hero 3D).

## Fase 2 — Fluxo mobile (1 PR)

- [x] Estado vazio em `not_found`.
- [x] Buscas recentes com confirmação (mobile).
- [x] Processamento com marcação de etapa concluída (✓).
- [x] Consulta: iframe PDF quando espelhado; aviso quando não.

## Fase 3 — Desktop (1 PR)

- [x] Grid 2 colunas resultados em ≥900px.
- [x] Hero com referência visual (`/design/mobile-mock.jpg`).
- [x] Link “Versão mobile” + manifest PWA (`manifest.webmanifest`).

## Fase 4 — Qualidade

- [ ] `npm`/manual: checklist contraste WCAG AA.
- [x] Roteiro 3 golden cases: [`design/golden-smoke.md`](design/golden-smoke.md) + `scripts/smoke_api.sh`.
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