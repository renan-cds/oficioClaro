# Deploy em VPS (Brasil) — passo a passo

Complementa [hospedagem.md](hospedagem.md). Arquivos em `deploy/`.

## Pré-requisitos

- VPS Ubuntu 22.04+ em **São Paulo** (ou região BR)
- Domínio apontando para o IP
- Usuário `oficio` (não root para o serviço)

## 1. Clonar e ambiente Python

```bash
sudo adduser --disabled-password oficio
sudo mkdir -p /opt/oficioClaro && sudo chown oficio:oficio /opt/oficioClaro
sudo -u oficio git clone https://github.com/renan-cds/oficioClaro.git /opt/oficioClaro
cd /opt/oficioClaro
sudo -u oficio python3 -m venv .venv
sudo -u oficio .venv/bin/pip install -r requirements.txt
```

## 2. Dados (PDFs + índice)

Na **sua rede** (portal PMB):

```bash
python scripts/harvest_dom.py --discover --from-year 2017 --download
python scripts/run_pipeline.py --skip-download
```

Envie para a VPS (não versionar no git):

```bash
rsync -avz --progress data/raw/ oficio@SEU_IP:/opt/oficioClaro/data/raw/
rsync -avz data/index/ oficio@SEU_IP:/opt/oficioClaro/data/index/
```

## 3. systemd + Nginx

```bash
sudo cp deploy/oficio-claro-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now oficio-claro-api
sudo cp deploy/nginx-oficioclaro.conf /etc/nginx/sites-available/oficioclaro
# editar server_name e root
sudo ln -s /etc/nginx/sites-available/oficioclaro /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d SEU_DOMINIO
```

## 4. Smoke test

```bash
./scripts/smoke_api.sh https://SEU_DOMINIO
```

## 5. Atualizações

```bash
cd /opt/oficioClaro && sudo -u oficio git pull
sudo systemctl restart oficio-claro-api
```

## Ollama (opcional)

Somente se a VM tiver **≥16 GB RAM** e você quiser `use_llm=true`. Instale Ollama na mesma máquina e defina `OFICIO_CLARO_AUTO_LLM=1` no unit file.