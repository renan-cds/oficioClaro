<<<<<<< HEAD
# Oracle Cloud — Always Free (fallback; não é o padrão)

Padrão atual: [`deploy/fly/README.md`](../fly/README.md).
=======
# Oracle Cloud — Always Free São Paulo (padrão IA)
>>>>>>> origin/main

Decisão: [`docs/infra-decisao.md`](../../docs/infra-decisao.md)

## 1. Conta

1. Acesse [oracle.com/br/cloud/free](https://www.oracle.com/br/cloud/free/).
2. Na inscrição, escolha **home region: Brazil East (São Paulo)** — `sa-saopaulo-1`.
3. Não ative pay-as-you-go a menos que precise fugir do erro “out of host capacity” em outros shapes (não é o padrão).

## 2. Instância

No console OCI → Compute → Instances → Create:

| Campo | Valor |
|-------|--------|
| Image | Ubuntu 22.04 **aarch64** |
| Shape | Ampere A1 **Flexible** — 2 OCPU, 12 GB RAM |
| Boot volume | 100 GB |
| Networking | VCN pública + assign public IPv4 |
| SSH key | sua chave pública |
| Cloud-init | colar conteúdo de `cloud-init.yaml` |

Se **out of host capacity**: aguardar e repetir (comum em SP) ou tentar **sa-vinhedo-1** com o mesmo shape.

## 3. Pós-boot

```bash
ssh ubuntu@IP_PUBLICO
sudo tail -f /var/log/cloud-init-output.log   # até concluir
curl -s http://127.0.0.1:8000/ | head
sudo /opt/oficioClaro/scripts/smoke_api.sh http://127.0.0.1:8000
```

## 4. Coleta DOM (na VM)

```bash
sudo -u oficio bash -lc 'cd /opt/oficioClaro && ./scripts/harvest_prod.sh'
```

## 5. Firewall OCI

- Security list: ingress **80, 443** de `0.0.0.0/0`
- `ufw` já liberado pelo cloud-init

## 6. Domínio (opcional, quando existir)

Cloudflare Free: registro A → IP da VM, proxy laranja opcional; certificado no Nginx com `certbot` na VM.