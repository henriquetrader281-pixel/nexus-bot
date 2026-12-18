#!/usr/bin/env python3
"""Gera criativos locais a partir de um link oficial de afiliado do Mercado Livre.

O script resolve o link para extrair metadados públicos, baixa a imagem Open Graph
quando disponível, cria uma Imagem A (1000x1500) e um Vídeo B curto (1080x1920).
Ele NÃO publica nem altera o link oficial.

Exemplo:
  python generate_creatives.py \
    --url https://meli.la/11v5uxd \
    --output-dir generated_creatives
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:
    from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips
except ImportError:
    try:
        from moviepy import AudioFileClip, ImageClip, concatenate_videoclips
    except ImportError:  # A imagem continua disponível sem a dependência de vídeo.
        AudioFileClip = ImageClip = concatenate_videoclips = None


USER_AGENT = "NexusBot-CreativeGenerator/1.0"
TIMEOUT = 20


@dataclass
class ProductData:
    official_affiliate_url: str
    resolved_url: str
    title: str
    image_url: Optional[str] = None
    price: Optional[str] = None
    marketplace: str = "Mercado Livre"


def require_http_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("O link precisa ser uma URL HTTP(S) completa.")
    return value


def fetch_product_data(official_url: str) -> ProductData:
    official_url = require_http_url(official_url)
    response = requests.get(
        official_url,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
        allow_redirects=True,
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    def meta(*keys: str) -> Optional[str]:
        for key in keys:
            tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
            if tag and tag.get("content"):
                return str(tag["content"]).strip()
        return None

    title = meta("og:title", "twitter:title") or (soup.title.get_text(" ", strip=True) if soup.title else "Produto Mercado Livre")
    image_url = meta("og:image", "twitter:image")

    def normalise_image(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        candidate = urljoin(response.url, str(value).strip())
        if not candidate.startswith(("http://", "https://")):
            return None
        if candidate.lower().endswith(".svg"):
            return None
        return candidate

    image_url = normalise_image(image_url)
    if not image_url:
        image_link = soup.find("link", attrs={"rel": lambda rel: rel and "image_src" in rel})
        image_url = normalise_image(image_link.get("href") if image_link else None)

    if not image_url:
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                data = json.loads(script.get_text(strip=True))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            candidates = data if isinstance(data, list) else [data]
            for item in candidates:
                if isinstance(item, dict):
                    value = item.get("image")
                    if isinstance(value, list):
                        value = value[0] if value else None
                    if isinstance(value, dict):
                        value = value.get("url")
                    image_url = normalise_image(value)
                    if image_url:
                        break
            if image_url:
                break

    if not image_url:
        for image_tag in soup.find_all("img"):
            value = image_tag.get("src") or image_tag.get("data-src") or image_tag.get("data-lazy-src")
            candidate = normalise_image(value)
            if candidate and not any(term in candidate.lower() for term in ("logo", "icon", "avatar")):
                image_url = candidate
                break

    price = meta("product:price:amount", "og:price:amount")
    return ProductData(
        official_affiliate_url=official_url,
        resolved_url=response.url,
        title=title[:180],
        image_url=image_url,
        price=price,
    )


def safe_name(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9À-ÿ]+", "_", value).strip("_")
    return value[:80] or "produto_mercado_livre"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if bold:
        candidates.append(Path(__file__).parent / "assets/fonts/Montserrat-ExtraBold.ttf")
    candidates.extend([
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    ])
    for candidate in candidates:
        if candidate.exists():
            try:
                return ImageFont.truetype(str(candidate), size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_text_by_width(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and draw.textbbox((0, 0), candidate, font=font)[2] > max_width:
            lines.append(current)
            current = word
            if len(lines) >= max_lines:
                break
        else:
            current = candidate
    if len(lines) < max_lines and current:
        lines.append(current)
    return lines[:max_lines]


def download_image(product: ProductData, output_dir: Path) -> Path:
    if not product.image_url:
        raise RuntimeError("A página não forneceu uma imagem Open Graph pública.")
    response = requests.get(product.image_url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    response.raise_for_status()
    source = output_dir / "source_product_image.jpg"
    source.write_bytes(response.content)
    with Image.open(source) as image:
        image.convert("RGB").save(source, format="JPEG", quality=94)
    return source


def fit_product(source: Path, size: tuple[int, int]) -> Image.Image:
    with Image.open(source) as image:
        return ImageOps.fit(image.convert("RGB"), size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.42))


def contain_product(source: Path, size: tuple[int, int]) -> Image.Image:
    """Preserva a proporção do produto em vez de esticá-lo para preencher o frame."""
    with Image.open(source) as image:
        return ImageOps.contain(image.convert("RGB"), size, method=Image.Resampling.LANCZOS)


def product_benefit(title: str) -> str:
    text = str(title).lower()
    rules = (
        (("fone", "headphone", "bluetooth", "ruído"), "Mais foco para ouvir o que importa."),
        (("organizador", "cozinha", "gaveta", "armário"), "Mais ordem, menos tempo procurando."),
        (("power bank", "carregador", "bateria"), "Energia para acompanhar sua rotina."),
        (("luminária", "monitor", "led", "luz"), "Uma rotina mais confortável e produtiva."),
        (("massagem", "massageador", "muscular"), "Relaxamento prático depois de um dia intenso."),
        (("aspirador", "limpeza"), "Limpeza rápida sem complicar."),
    )
    for terms, benefit in rules:
        if any(term in text for term in terms):
            return benefit
    return "Uma solução prática para facilitar sua rotina."


def rounded_mask(size: tuple[int, int], radius: int = 32) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def make_ad_frame(product: ProductData, source: Path, size: tuple[int, int], headline: str, subline: str, scene: int = 0) -> Image.Image:
    """Monta um frame publicitário com produto preservado e composição editorial."""
    width, height = size
    background = fit_product(source, size).filter(ImageFilter.GaussianBlur(22))
    overlay = Image.new("RGBA", size, (5, 12, 24, 170))
    background = Image.alpha_composite(background.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(background)
    accent = "#67e8b5"
    white = "#f8fafc"
    muted = "#cbd5e1"
    small = load_font(max(24, width // 36), bold=True)
    headline_font = load_font(max(48, width // 15), bold=True)
    body = load_font(max(28, width // 30))
    cta_font = load_font(max(24, width // 34), bold=True)

    # Cartão do produto: preserva proporção, borda e sombra visual.
    card_w, card_h = int(width * .78), int(height * .40)
    card_x, card_y = (width - card_w) // 2, int(height * .16)
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle((card_x + 10, card_y + 14, card_x + card_w + 10, card_y + card_h + 14), radius=34, fill=(0, 0, 0, 130))
    background = Image.alpha_composite(background.convert("RGBA"), shadow).convert("RGB")
    draw = ImageDraw.Draw(background)
    draw.rounded_rectangle((card_x, card_y, card_x + card_w, card_y + card_h), radius=34, fill="#f8fafc")
    product_img = contain_product(source, (card_w - 70, card_h - 70))
    px = card_x + (card_w - product_img.width) // 2
    py = card_y + (card_h - product_img.height) // 2
    background.paste(product_img, (px, py), rounded_mask(product_img.size, 18))
    draw = ImageDraw.Draw(background)

    draw.text((54, 62), "NEXUS SELECT", font=small, fill=accent)
    title_lines = wrap_text_by_width(draw, headline, headline_font, width - 108, max_lines=2)
    text_y = int(height * .61)
    for line in title_lines:
        draw.text((54, text_y), line, font=headline_font, fill=white)
        text_y += headline_font.size + 8
    for line in wrap_text_by_width(draw, subline, body, width - 108, max_lines=2):
        draw.text((54, text_y + 12), line, font=body, fill=muted)
        text_y += body.size + 10
    cta = "VER OFERTA OFICIAL"
    cta_w = draw.textbbox((0, 0), cta, font=cta_font)[2] + 62
    cta_y = height - 112
    draw.rounded_rectangle((54, cta_y, 54 + cta_w, cta_y + 62), radius=18, fill=accent)
    draw.text((85, cta_y + 17), cta, font=cta_font, fill="#06130b")
    if scene == 2:
        draw.text((width - 360, cta_y + 20), "Confira preço e disponibilidade", font=body, fill=muted)
    return background


def draw_gradient(image: Image.Image, start_y: int) -> None:
    pixels = image.load()
    width, height = image.size
    for y in range(max(0, start_y), height):
        alpha = int(210 * ((y - start_y) / max(1, height - start_y)))
        for x in range(width):
            r, g, b = pixels[x, y]
            pixels[x, y] = (int(r * (1 - alpha / 255)), int(g * (1 - alpha / 255)), int(b * (1 - alpha / 255)))


def make_image_a(product: ProductData, source: Path, output_dir: Path) -> Path:
    title = " ".join(product.title.replace(" - Mercado Livre", "").split()[:8])
    canvas = make_ad_frame(product, source, (1000, 1500), title, product_benefit(title))
    output = output_dir / "creative_image_a.jpg"
    canvas.save(output, quality=94, optimize=True)
    return output


def _with_duration(clip, duration: float):
    method = getattr(clip, "with_duration", None) or getattr(clip, "set_duration")
    return method(duration)


def _with_audio(clip, audio):
    method = getattr(clip, "with_audio", None) or getattr(clip, "set_audio")
    return method(audio)


def _subclip(audio, end: float):
    method = getattr(audio, "subclipped", None) or getattr(audio, "subclip")
    return method(0, end)


def make_video_b(product: ProductData, source: Path, output_dir: Path, audio_path: Optional[Path] = None, caption_lines: Optional[list[str]] = None, music_path: Optional[Path] = None) -> Path:
    if concatenate_videoclips is None or ImageClip is None:
        raise RuntimeError("MoviePy não está instalado. Adicione moviepy ao ambiente para gerar vídeo.")
    size = (1080, 1920)
    product_name = " ".join(product.title.replace(" - Mercado Livre", "").split()[:6]) or "Produto selecionado"
    marketplace = product.marketplace or "Mercado Livre"
    price_line = f"Preço encontrado: {product.price}." if product.price else "Confira preço e disponibilidade na oferta oficial."
    captions = [str(item).strip() for item in (caption_lines or []) if str(item).strip()]
    hook_caption = captions[0] if captions else "Você ainda sofre com isso?"
    benefit_caption = captions[1] if len(captions) > 1 else f"Conheça uma solução prática para a rotina."
    cta_caption = captions[2] if len(captions) > 2 else price_line
    scenes = [(hook_caption, "Pare de improvisar e veja uma solução pensada para a rotina."), (product_name, product_benefit(product_name)), (benefit_caption, "Produto real, imagem do anúncio e oferta oficial."), ("Pronto para decidir?", cta_caption)]
    frame_paths = []
    for index, (headline, subline) in enumerate(scenes, start=1):
        frame = make_ad_frame(product, source, size, headline, subline, scene=index - 1)
        frame_path = output_dir / f"video_frame_{index}.jpg"
        frame.save(frame_path, quality=92)
        frame_paths.append(frame_path)

    clips = [_with_duration(ImageClip(str(path)), 2.8) for path in frame_paths]
    video = concatenate_videoclips(clips, method="compose")
    output = output_dir / "creative_video_b.mp4"
    if audio_path and audio_path.exists():
        from moviepy.audio.AudioClip import CompositeAudioClip
        voice = AudioFileClip(str(audio_path))
        tracks = [_subclip(voice, min(voice.duration, video.duration)).volumex(1.0)]
        if music_path and music_path.exists():
            music = AudioFileClip(str(music_path))
            tracks.append(_subclip(music, min(music.duration, video.duration)).volumex(0.11))
        video = _with_audio(video, CompositeAudioClip(tracks))
    video.write_videofile(str(output), fps=24, codec="libx264", audio_codec="aac", logger=None)
    video.close()
    for clip in clips:
        clip.close()
    return output


def generate_creatives(official_url: str, output_dir: str, audio_path: str | None = None) -> dict:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    product = fetch_product_data(official_url)
    source = download_image(product, output)
    image = make_image_a(product, source, output)
    video = make_video_b(product, source, output, Path(audio_path) if audio_path else None)
    manifest = {
        "product": asdict(product),
        "image_a": str(image),
        "video_b": str(video),
        "publication": "not_executed",
        "note": "O link oficial foi preservado e nenhum canal social foi acionado.",
    }
    (output / "creative_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="link oficial do afiliado, por exemplo https://meli.la/...")
    parser.add_argument("--output-dir", default="generated_creatives", help="diretório de saída")
    parser.add_argument("--audio", help="arquivo MP3/WAV opcional para narração")
    args = parser.parse_args()
    manifest = generate_creatives(args.url, args.output_dir, args.audio)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
