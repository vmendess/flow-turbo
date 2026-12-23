# SPEC — Pipeline de personas L0..L9

## Contexto
`packages/_incoming/jeff/` é repo auditado. Já faz geração 0-crédito no Flow por
RPC (batchexecute) em aba Chrome real. Extensão carregada, `window.__FLOW`
confirmado com uploadImage/generateImage/generateVideo/checkStatus/core/info.
Tier 3 confirmado, modelos de custo 0 confirmados. Ambiente pronto, não
diagnostique o ambiente.

## Correções no repo (primeiro, antes de tudo)
1. `CDP_URL_PADRAO` -> ler `os.environ["FLOW_CDP_PORT"]`.
2. `pos_producao_gpu.py`: só trim + h264_nvenc. Remover faster-whisper.
3. Seleção de vídeo: filtrar `costs["3"] === 0`, fallback fixo
   `veo_3_1_i2v_lite_low_priority`. Imagem: `BELUGA` fixo (catálogo de imagem
   não traz `costs`).
4. Saldo: `await window.__FLOW.core.credito()` antes de cada lote. Se drenar,
   abortar com `SALDO_DRENADO`.

## Camadas

L0 `src/persona_fonte.py` — recebe URL de foto de perfil, baixa com `?width=720`,
valida exatamente 1 rosto frontal (rejeita logo, grupo, perfil), upscale 2x,
grava `personas/<id>/fonte.jpg`.
Aceite: ~1440px, 1 rosto detectado.

L1 `src/flow_bridge.py` — fonte.jpg em base64 puro (remove `data:` e MIME), chama
`__FLOW.uploadImage`, retorna mediaId.
Aceite: UUID válido. `UPLOAD_SEM_ID_EXATO` é bug de string no base64, corrigir.

L2 `src/take_gen.py` — 8 takes do MESMO mediaId, cadência 2.2s, modelo do filtro,
prompt sequenciado por segundo: "0s neutro, pisca; 2s vira devagar à esquerda;
4s vira à direita; 6s volta ao centro e inclina levemente. Selfie de celular na
mão, drift sutil, luz indoor suave, micro-movimentos contínuos."
Depois de cada take, upscale 1080p.
Aceite: 8 UUIDs, nenhum UNUSUAL_ACTIVITY.

L3 `src/curadoria.py` — motion score por diferença de frames, descarta travado e
rosto deformado (>30% dos frames sem face), mantém top 2, trim 8s, nvenc sem áudio.
Aceite: 2 mp4 em `takes/<id>/`.

L4 `src/obs_driver.py` — websocket OBS (obs-websocket v5): cena 720x1280, fonte
Media Source com looping e restart_when_active, `start(path)` / `stop()`.
Aceite: OBS com cena ativa e virtual cam ligada.

L5 `src/verify_bridge.py` — conecta no perfil AdsPower da persona via CDP,
`Browser.grantPermissions` para câmera, seleciona "OBS Virtual Camera" no
dropdown, inicia, observa, retorna aprovado/reprovado + screenshot.
Aceite: screenshot com virtual cam ativa e selecionada.

L6 `src/orquestrador.py` — SQLite `persona(id, url_foto, email, perfil_id, status)`
e `take(id, persona_id, score, path, escolhido)`. Fluxo L0->L1->L2->L3->L4->L5.
Reprovou: consome o 2º take. Reprovou 2x: status `falha`.
Aceite: rodar 1 persona de teste até `verificado=1`.

L7 `src/gate.py` — `pode_aquecer(persona_id)` só True com `verificado=1`.
Documentar o ponto de chamada no warmup existente.

L8 `src/conta_builder.py` — automação de cadastro:
1. Gera email catch-all aleatório `<slug>@toquedefe.app`.
2. Cria perfil AdsPower: `POST {ADSPOWER_BASE}/api/v1/user/create` com
   `group_id` e `proxy_config` (proxy residencial BR). Guarda `user_id`.
3. Abre: `GET {ADSPOWER_BASE}/api/v1/browser/start?user_id=...` -> pega
   `ws.puppeteer` e conecta Playwright via `connect_over_cdp`.
4. Preenche cadastro do Facebook (nome, email catch-all, senha de `.env`).
5. SMS: `GET {SMS_BASE}/get-number?token={SMS_TOKEN}&country_id=150&application_id=124`
   -> `request_id`. Preenche o número. Faz polling em
   `GET {SMS_BASE}/get-sms?token=...&request_id=...` até 180s. Ao receber código,
   preenche e confirma. Fecha com `set-status=ready`.
6. Chega na tela de selfie -> grava status `pendente_verificacao` e chama L6.
Aceite: perfil criado com proxy, conta criada e status `pendente_verificacao`.

L9 `src/warmup.py` — só personas com `pode_aquecer`. Aquece (scroll, like,
pausa), cria página, posta, DM. Cadência humana, 1 ação por ciclo.

## Ordem
Fase A: correções + L0..L3. Roda L0 numa persona real, mostra 1 take em disco.
PARA.
Fase B: L4..L7.
Fase C: L8..L9.

## Pronto quando
`python src/orquestrador.py --persona <url>` produz take aprovado, passa por L5,
grava `verificado=1`, e `warmup.py` só pega `verificado=1`.


Estado real do repo (NÃO REFAZER)
L0..L7 existem e passaram aceite. Screenshots em logs/l5_feed.jpg e
logs/l5_selfie.jpg. Driver de câmera: src/persona_browser.py, adapters
chrome_local (padrão, --user-data-dir=perfis/<id>) e dolphin (automation=true).
AdsPower NÃO é usado no L5. L8 já existe em src/conta_builder.py e será
adaptado, não reescrito do zero. Não reescreva L0..L7, só integre.

L8 revisado — IP local, sem proxy
Driver fixo chrome_local. Teto de 3 personas ativas por IP: conta persona com
status != falha e barra a 4ª com IP_LOTADO. Sem proxy nesta fase.

Fluxo: email catch-all <slug>@toquedefe.app -> perfil chrome_local -> cadastro
no Facebook -> SMS via SMS_BASE -> tela de selfie -> status pendente_verificacao
-> chama L6.

Migração de IP (L10, só depois do facial aprovado): conta verificada e aquecida
migra para proxy residencial da MESMA região, uma vez, e fica. Dolphin pago
entra aqui.

Aceite L8: 1 conta criada, SMS recebido, status pendente_verificacao, facial
aprovado por L5. Imprime tempo total do ciclo em segundos.
