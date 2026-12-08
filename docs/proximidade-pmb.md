# Proximidade PMB × Ofício Claro

**O retorno da prefeitura não é gabarito.** Serve só como teste de proximidade na janela recente do portal (~50 hits OR). O espelho local cobre histórico e a política de match filtra ruído que o portal lista.

## Como rodar

```bash
python scripts/proximity_pmb_check.py https://oficio-claro-bauru.fly.dev
```

## Leitura dos sinais

| Sinal | Significado |
|-------|-------------|
| `overlap` alto | Mesmos PDFs na janela do portal e na resposta filtrada |
| `pmb_after_filter: 0` + hits no espelho | Portal OR ruidoso; nós acertamos via índice/espelho (esperado) |
| `only_ours` com edições antigas | Histórico fora da janela PMB — espelho fazendo o trabalho |
| Paridade numérica (ex.: 37135) | Proximidade forte: count/URLs alinhados ao locator |

## Resultado ao vivo (2026-12-08)

Base: `https://oficio-claro-bauru.fly.dev`

| Caso | Nosso | Janela PMB | Overlap | Leitura |
|------|------:|-----------:|--------:|---------|
| protocolo `37135` | 18 | 18 | 18 (100%) | Proximidade forte — paridade |
| `renan costa dos santos` | 5 | 50 raw / 0 pós-filtro | 0 na janela recente | Portal OR; hits reais no espelho (3755–3768, **4099**) |
| `exoneração renan…` | 5 (incl. **4099**) | 50 raw / 0 pós-filtro | 0 na janela recente | Idem; política estrita + espelho |
| `exoneração ana beatriz corpassi` | 7 (incl. **4151**) | 50 raw / 0 pós-filtro | 4 PDFs | Proximidade parcial na janela + alvo no espelho |

### Conclusão

- **Bate em proximidade útil** onde o portal é preciso (protocolo).
- **Não deve bater 1:1** em nome/exoneração: o portal devolve ~50 edições recentes por OR; nós filtramos a zero no HTML e complementamos com espelho — comportamento desejado, não regressão.
- Alvos críticos (**4099** Renan, **4151** Corpassi) aparecem na resposta do Ofício Claro mesmo quando fora ou ruidosos na janela PMB.
