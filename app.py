from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

import streamlit as st

from autonomous_engine import run_autonomous_scan
import campaign_state
from auth import check_password as password_matches, configured_password


st.set_page_config(page_title="Nexus · Sales OS", page_icon="N", layout="wide", initial_sidebar_state="expanded")


st.markdown(
    """
<style>
:root { --nx-bg:#080b12; --nx-panel:#111722; --nx-line:#222c3c; --nx-text:#f5f7fb; --nx-muted:#8f9bad; --nx-accent:#67e8b5; --nx-blue:#79a7ff; }
.stApp { background: radial-gradient(circle at 85% 0%, #142543 0, #080b12 34rem), var(--nx-bg); color:var(--nx-text); }
[data-testid="stHeader"] { background:transparent; }
[data-testid="stSidebar"] { background:#0b1019; border-right:1px solid var(--nx-line); }
[data-testid="stSidebar"] .block-container { padding-top:2rem; }
.nx-brand { letter-spacing:.18em; font-size:.72rem; color:var(--nx-accent); font-weight:800; }
.nx-hero h1 { font-size: clamp(2.2rem, 4vw, 4.1rem); line-height:.98; margin:.35rem 0 1rem; letter-spacing:-.055em; }
.nx-hero p { max-width:690px; color:var(--nx-muted); font-size:1.04rem; }
.nx-kicker { color:var(--nx-blue); font-size:.78rem; font-weight:700; text-transform:uppercase; letter-spacing:.12em; }
.nx-card { background:linear-gradient(145deg,rgba(20,28,43,.94),rgba(12,16,25,.94)); border:1px solid var(--nx-line); border-radius:18px; padding:1.05rem 1.15rem; min-height:140px; }
.nx-card h3 { margin:.2rem 0 .45rem; font-size:1rem; }
.nx-card p { color:var(--nx-muted); font-size:.86rem; margin:.25rem 0; }
.nx-score { color:var(--nx-accent); font-size:1.5rem; font-weight:800; }
.nx-tag { display:inline-block; border:1px solid #345070; border-radius:999px; padding:.2rem .55rem; color:#b7c9e5; font-size:.7rem; margin:.15rem .15rem 0 0; }
.nx-section { margin:2rem 0 .8rem; }
div[data-testid="stMetric"] { background:rgba(17,23,34,.75); border:1px solid var(--nx-line); padding:.8rem; border-radius:14px; }
button[kind="primary"] { border:0; background:linear-gradient(90deg,#55dca8,#80a9ff); color:#07111b; font-weight:800; }
</style>
""",
    unsafe_allow_html=True,
)


def check_password() -> bool:
    def password_entered() -> None:
        if password_matches(st.session_state.get("password", "")):
            st.session_state.password_correct = True
            st.session_state.pop("password", None)
        else:
            st.session_state.password_correct = False

    if configured_password() is None:
        st.error("Configure NEXUS_PASSWORD nos Secrets antes de iniciar o Nexus.")
        return False
    if st.session_state.get("password_correct"):
        return True
    st.markdown('<div class="nx-brand">NEXUS SALES OS</div>', unsafe_allow_html=True)
    st.title("Acesso privado")
    st.caption("Seu centro de mineração e criação comercial.")
    st.text_input("Chave de Acesso Nexus", type="password", on_change=password_entered, key="password")
    if st.session_state.get("password_correct") is False:
        st.error("Senha incorreta.")
    return False


def _price(value: Any) -> str:
    try:
        return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "Preço não informado"


def _product_card(item: dict[str, Any], index: int) -> None:
    title = html.escape(str(item.get("title") or item.get("produto") or "Produto encontrado"))
    marketplace = html.escape(str(item.get("marketplace") or "Marketplace"))
    heat = int(item.get("heat") or item.get("calor") or 0)
    st.markdown(
        f'<div class="nx-card"><span class="nx-tag">{marketplace}</span><span class="nx-tag">triangulado</span>'
        f'<h3>{title}</h3><p>{_price(item.get("price"))}</p><span class="nx-score">{heat}/100</span><span style="color:#8f9bad;font-size:.78rem"> calor comercial</span></div>',
        unsafe_allow_html=True,
    )
    if st.button("Usar este produto", key=f"use_product_{index}", use_container_width=True):
        campaign_state.set_from_product(item, source="nexus_auto_miner")
        st.session_state.selected_product = item
        st.rerun()


def _mine_all() -> None:
    result = run_autonomous_scan(limit=12)
    st.session_state.mined_products = result.products
    st.session_state.mining_errors = result.errors
    st.session_state.mining_metrics = result.as_dict()


def _render_main() -> None:
    campaign = campaign_state.get_campaign()
    products = st.session_state.get("mined_products", [])
    st.markdown('<div class="nx-hero"><div class="nx-brand">NEXUS SALES OS · AUTONOMOUS MODE</div><h1>Encontre o próximo<br><span style="color:#67e8b5">produto vencedor.</span></h1><p>O Nexus cruza demanda, evidência de marketplace e potencial de conversão. Você revisa os melhores achados e transforma um deles em campanha.</p></div>', unsafe_allow_html=True)

    cta, hint = st.columns([1, 2])
    with cta:
        if st.button("Minerar os 3 marketplaces", type="primary", use_container_width=True):
            with st.spinner("Triangulando oportunidades reais..."):
                _mine_all()
            st.rerun()
    with hint:
        st.caption("Mercado Livre · Shopee · Amazon  |  links e imagens precisam vir do mesmo anúncio")

    if products:
        st.markdown('<div class="nx-section"><span class="nx-kicker">Radar de oportunidades</span><h2>Os melhores achados</h2></div>', unsafe_allow_html=True)
        cols = st.columns(3)
        for index, item in enumerate(products[:6]):
            with cols[index % 3]:
                _product_card(item, index)
        if st.session_state.get("mining_errors"):
            with st.expander("Ver avisos da mineração"):
                st.write("\n".join(st.session_state.mining_errors))
    else:
        st.markdown('<div class="nx-card" style="margin-top:2rem"><span class="nx-kicker">Primeiro passo</span><h3>O radar está pronto.</h3><p>Clique em “Minerar os 3 marketplaces”. Você não precisa digitar um produto.</p></div>', unsafe_allow_html=True)

    if campaign.get("product_name"):
        st.markdown('<div class="nx-section"><span class="nx-kicker">Produto selecionado</span><h2>Construir campanha</h2></div>', unsafe_allow_html=True)
        left, right = st.columns([1.35, 1])
        with left:
            st.markdown(f"### {campaign['product_name']}")
            st.caption(f"{campaign.get('marketplace') or 'Marketplace'} · {_price(campaign.get('price'))} · calor {campaign.get('heat', 0)}/100")
            campaign_state.set_campaign(
                official_affiliate_url=st.text_input("Link oficial de afiliado", value=campaign.get("official_affiliate_url", ""), placeholder="https://...", key="affiliate_url_main"),
                pain=st.text_input("Ângulo da campanha", value=campaign.get("pain", ""), key="pain_main"),
            )
            if st.button("Gerar copy de conversão", type="primary", key="generate_copy_main"):
                from simple_mode import analisar_palavras_chave, gerar_copy
                current = campaign_state.get_campaign()
                analysis = analisar_palavras_chave(current["product_name"], current.get("pain", ""), ", ".join(current.get("keywords", [])))
                copy_text, warning = gerar_copy(current, analysis)
                campaign_state.set_campaign(copy=copy_text, copy_final=copy_text, hooks=analysis["hooks"], keywords=analysis["keywords"], caption=analysis["caption"])
                if warning:
                    st.info(warning)
                st.rerun()
        with right:
            image = campaign.get("image_url")
            if image:
                st.image(image, caption="Imagem associada ao anúncio", use_container_width=True)
            else:
                st.info("Este anúncio não trouxe imagem pública.")

        current = campaign_state.get_campaign()
        if current.get("copy_final"):
            with st.expander("Copy gerada", expanded=True):
                st.text_area("Texto", current["copy_final"], height=220, key="generated_copy_preview")
                if current.get("official_affiliate_url"):
                    st.link_button("Abrir oferta oficial", current["official_affiliate_url"])


def _render_creatives() -> None:
    campaign = campaign_state.get_campaign()
    st.markdown('<div class="nx-kicker">Creative lab</div><h1>Imagem, áudio e vídeo</h1>', unsafe_allow_html=True)
    if not campaign.get("product_name"):
        st.info("Selecione um produto no Radar primeiro.")
        return
    st.write(f"Campanha ativa: **{campaign['product_name']}**")
    if st.button("Gerar pacote de mídia", type="primary"):
        try:
            from media_pipeline import generate_campaign_media
            with st.spinner("Preparando imagem e vídeo..."):
                manifest = generate_campaign_media(campaign)
            campaign_state.set_campaign(image_path=manifest.get("image_a"), video_path=manifest.get("video_b"), media_manifest=manifest)
            st.success("Pacote gerado.")
        except Exception as exc:
            st.warning(f"Mídia ainda não disponível neste ambiente: {exc}")
    campaign = campaign_state.get_campaign()
    media_cols = st.columns(2)
    with media_cols[0]:
        if campaign.get("image_path") and Path(campaign["image_path"]).is_file():
            st.image(campaign["image_path"], use_container_width=True)
    with media_cols[1]:
        if campaign.get("video_path") and Path(campaign["video_path"]).is_file():
            st.video(campaign["video_path"])


def _render_advanced() -> None:
    st.markdown('<div class="nx-kicker">Control center</div><h1>Operação e integrações</h1>', unsafe_allow_html=True)
    st.caption("Áreas avançadas ficam fora do caminho principal para manter o uso diário simples.")
    campaign = campaign_state.get_campaign()
    m1, m2, m3 = st.columns(3)
    m1.metric("Campanha ativa", "Sim" if campaign.get("product_name") else "Não")
    m2.metric("Produtos minerados", len(st.session_state.get("mined_products", [])))
    m3.metric("Publicação", "Manual")
    metrics = st.session_state.get("mining_metrics", {})
    if metrics:
        st.caption(
            f"Último radar: {metrics.get('duration_ms', 0)} ms · "
            f"marketplaces OK: {', '.join(metrics.get('marketplaces_ok', [])) or 'nenhum'} · "
            f"fonte: {metrics.get('source', 'não informado')}"
        )
    with st.expander("Status das APIs"):
        try:
            from social_api_config import integration_status
            st.json(integration_status())
        except Exception:
            st.info("Módulo de status social ainda não está disponível.")
    with st.expander("Limpar sessão"):
        st.caption("Remove somente a campanha e os resultados desta sessão.")
        if st.button("Limpar campanha e radar", type="secondary"):
            campaign_state.clear_campaign()
            st.session_state.pop("mined_products", None)
            st.rerun()


if not check_password():
    st.stop()

with st.sidebar:
    st.markdown('<div class="nx-brand">NEXUS</div>', unsafe_allow_html=True)
    st.caption("Sales OS · modo autônomo")
    campaign = campaign_state.get_campaign()
    if campaign.get("product_name"):
        st.success("Campanha ativa")
        st.caption(campaign["product_name"])
    else:
        st.info("Nenhuma campanha selecionada")
    st.divider()
    st.caption("O Nexus minera automaticamente os três marketplaces. A publicação permanece manual.")

_render_main()

if campaign_state.get_campaign().get("product_name"):
    st.divider()
    _render_creatives()

st.divider()
with st.expander("Configurações e status", expanded=False):
    _render_advanced()
