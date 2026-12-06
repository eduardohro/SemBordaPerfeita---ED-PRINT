#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SEM BORDA PERFEITA
------------------
Prepara imagens, PDFs e documentos Word para impressao SEM BORDA sem que a
impressora corte o conteudo importante perto da margem.

Como funciona:
  Na impressao sem borda a impressora "estoura" a imagem alguns milimetros
  para alem do papel (para nao sobrar friso branco). Tudo que esta nessa faixa
  externa e cortado.  Este programa:
    1) encolhe levemente o conteudo para ele ficar dentro da area segura;
    2) estende o fundo ate a borda do papel (espelhando o padrao da borda),
       assim o papel continua totalmente coberto, sem friso branco.
  - Imagens: continuam em resolucao total.
  - PDF: o conteudo original e mantido como VETOR (textos e logos nitidos).
  - Word: e convertido para PDF (nao vira imagem) e segue o mesmo caminho.

Uso:
  python SemBordaPerfeita.py                 -> abre a janela
  python SemBordaPerfeita.py arq1 arq2 ...   -> processa direto (margem 3 mm)
"""
import io
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading

import numpy as np
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

try:
    import pypdfium2 as pdfium
except Exception:  # pragma: no cover
    pdfium = None

Image.MAX_IMAGE_PIXELS = None
MM = 72.0 / 25.4  # pontos por milimetro

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
WORD_EXT = {".doc", ".docx", ".odt", ".rtf"}

PAPERS = {
    "Automatico (imagem = A4 / PDF e Word = tamanho original)": "auto",
    "Manter tamanho original": None,
    "A4": (210, 297),
    "A3": (297, 420),
    "A5": (148, 210),
    "Carta": (215.9, 279.4),
    "10 x 15 cm": (100, 150),
    "13 x 18 cm": (130, 180),
    "15 x 21 cm": (150, 210),
}
FILLS = ["Automatico", "Espelhar a borda", "Esticar cor da borda", "Branco"]


# ---------------------------------------------------------------- geometria
FITS = {
    "Manter proporcao (encaixa na area segura e preenche a sobra)": "fit",
    "Esticar ate a area segura (margem) e preencher so a margem": "stretch_safe",
    "Esticar ate a borda do papel (sem preenchimento)": "stretch_full",
}


def layout(cw, ch, paper_mm, margin_mm, fit="fit"):
    """cw/ch: tamanho do conteudo (pt).
    Retorna pagina (W,H), escalas (sx,sy) e deslocamento (ox,oy).
      fit            -> escala uniforme; a sobra vira fundo estendido
      stretch_safe   -> estica (distorce) ate a area segura; so a margem e estendida
      stretch_full   -> estica ate a borda do papel; nada e estendido"""
    m = margin_mm * MM
    if paper_mm is None:
        W, H = cw, ch
    else:
        W, H = paper_mm[0] * MM, paper_mm[1] * MM
        if (cw >= ch) != (W >= H):  # gira o papel para acompanhar o conteudo
            W, H = H, W
    if fit == "stretch_safe":
        sx, sy = (W - 2 * m) / cw, (H - 2 * m) / ch
        ox = oy = m
    elif fit == "stretch_full":
        sx, sy = W / cw, H / ch
        ox = oy = 0.0
    else:
        sx = sy = min((W - 2 * m) / cw, (H - 2 * m) / ch)
        ox = (W - cw * sx) / 2.0
        oy = (H - ch * sy) / 2.0
    return W, H, sx, sy, ox, oy


def _aviso_distorcao(sx, sy, log):
    d = abs(sx / sy - 1.0) * 100
    if d >= 0.5:
        log(f"   aviso: imagem esticada, distorcao de {d:.1f}% (largura x altura)")


def _extend_axis(arr, pad, strip, axis):
    """Estende 'pad' pixels dos dois lados do eixo, repetindo (espelhado) so a
    faixa mais externa de 'strip' pixels. Assim a textura da borda continua,
    mas nenhum texto/logo da area interna e trazido para a faixa extra."""
    if pad <= 0:
        return arr
    strip = max(1, min(strip, arr.shape[axis] // 2))
    first = np.take(arr, range(0, strip), axis=axis)
    last = np.take(arr, range(arr.shape[axis] - strip, arr.shape[axis]), axis=axis)
    pw = [(0, 0)] * arr.ndim
    pw[axis] = (pad, 0)
    before = np.take(np.pad(first, pw, mode="symmetric"), range(0, pad), axis=axis)
    pw[axis] = (0, pad)
    after_full = np.pad(last, pw, mode="symmetric")
    after = np.take(after_full, range(strip, strip + pad), axis=axis)
    return np.concatenate([before, arr, after], axis=axis)


def pad_background(img, pad_x_px, pad_y_px, fill, strip_px=12):
    """Estende a imagem em volta (textura da borda, cor da borda ou branco)."""
    px, py = int(round(pad_x_px)), int(round(pad_y_px))
    arr = np.asarray(img)
    if fill == "Automatico":
        t = max(2, int(min(arr.shape[0], arr.shape[1]) * 0.02))
        band = np.concatenate([
            arr[:t].reshape(-1, 3), arr[-t:].reshape(-1, 3),
            arr[:, :t].reshape(-1, 3), arr[:, -t:].reshape(-1, 3)])
        fill = "Esticar cor da borda" if band.std(axis=0).mean() < 12 else "Espelhar a borda"
    if fill == "Espelhar a borda":
        out = _extend_axis(arr, py, strip_px, 0)
        out = _extend_axis(out, px, strip_px, 1)
    elif fill == "Esticar cor da borda":
        out = np.pad(arr, ((py, py), (px, px), (0, 0)), mode="edge")
    else:
        out = np.pad(arr, ((py, py), (px, px), (0, 0)), mode="constant", constant_values=255)
    return Image.fromarray(np.ascontiguousarray(out))


def unique_path(path):
    base, ext = os.path.splitext(path)
    n, p = 2, path
    while os.path.exists(p):
        p = f"{base}_{n}{ext}"
        n += 1
    return p


# ------------------------------------------------------------------ imagens
def process_image(src, out, paper, margin_mm, fill, fit="fit", log=print):
    img = Image.open(src)
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        img = bg
    else:
        img = img.convert("RGB")

    dpi = 300.0
    try:
        d = float(Image.open(src).info.get("dpi", (300, 300))[0])
        if 72 < d <= 1200:
            dpi = d
    except Exception:
        pass
    cw, ch = img.width * 72.0 / dpi, img.height * 72.0 / dpi

    if paper == "auto":
        paper = (210, 297)
    W, H, sx, sy, ox, oy = layout(cw, ch, paper, margin_mm, fit)
    _aviso_distorcao(sx, sy, log)
    kx, ky = sx * 72.0 / dpi, sy * 72.0 / dpi  # pontos por pixel na pagina
    padded = pad_background(img, ox / kx, oy / ky, fill,
                            strip_px=round(1.5 * MM / ((kx + ky) / 2)))

    c = canvas.Canvas(out, pagesize=(W, H))
    c.drawImage(ImageReader(padded), 0, 0, W, H)
    c.showPage()
    c.save()


# ---------------------------------------------------------------------- PDF
def process_pdf(src, out, paper, margin_mm, fill, fit="fit", log=print):
    if pdfium is None:
        raise RuntimeError("Falta instalar: pip install pypdfium2")
    if paper == "auto":
        paper = None
    # Paginas precisam estar ligadas a um "writer" (exigencia do pypdf 5+/7)
    try:
        src_writer = PdfWriter(clone_from=src)
    except TypeError:  # pypdf antigo
        src_writer = PdfWriter()
        for pg_ in PdfReader(src).pages:
            src_writer.add_page(pg_)
    doc = pdfium.PdfDocument(src)
    writer = PdfWriter()

    for i, page in enumerate(src_writer.pages):
        page.transfer_rotation_to_content()
        box = page.cropbox
        left, bottom = float(box.left), float(box.bottom)

        pg = doc[i]
        cw, ch = pg.get_size()
        scale = min(3.0, 2600.0 / max(cw, ch))
        bmp = pg.render(scale=scale).to_pil().convert("RGB")

        W, H, sx, sy, ox, oy = layout(cw, ch, paper, margin_mm, fit)
        if i == 0:
            _aviso_distorcao(sx, sy, log)
        padded = pad_background(bmp, ox / sx * scale, oy / sy * scale, fill,
                                strip_px=round(1.5 * MM * scale / ((sx + sy) / 2)))

        # Fundo: so o "anel" em volta do conteudo (o centro continua vetorial)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(W, H))
        ov = 1.0  # 1 pt de sobreposicao sob o conteudo, evita fresta
        p = c.beginPath()
        p.rect(0, 0, W, H)
        p.rect(ox + ov, oy + ov, max(1, cw * sx - 2 * ov), max(1, ch * sy - 2 * ov))
        c.saveState()
        c.clipPath(p, stroke=0, fill=0, fillMode=0)  # 0 = even-odd
        c.drawImage(ImageReader(padded), 0, 0, W, H)
        c.restoreState()
        c.showPage()
        c.save()
        buf.seek(0)

        new_page = writer.add_page(PdfReader(buf).pages[0])
        tr = Transformation().translate(-left, -bottom).scale(sx, sy).translate(ox, oy)
        new_page.merge_transformed_page(page, tr)

    with open(out, "wb") as f:
        writer.write(f)


# --------------------------------------------------------------------- Word
def word_to_pdf(src, tmpdir):
    out = os.path.join(tmpdir, os.path.splitext(os.path.basename(src))[0] + ".pdf")
    # 1) Microsoft Word (se instalado) via docx2pdf
    if os.name == "nt":
        try:
            from docx2pdf import convert
            convert(src, out)
            if os.path.exists(out):
                return out
        except Exception:
            pass
    # 2) LibreOffice
    cands = [shutil.which("soffice"), shutil.which("libreoffice"),
             r"C:\Program Files\LibreOffice\program\soffice.exe",
             r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"]
    for exe in cands:
        if exe and os.path.exists(exe):
            subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", tmpdir, src],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
            if os.path.exists(out):
                return out
    raise RuntimeError("Nao consegui converter o Word. Instale o Microsoft Word "
                       "(com 'pip install docx2pdf') ou o LibreOffice (gratuito).")


# ----------------------------------------------------------------- principal
def render_pdf_to_png(pdf_path, base, dpi=600):
    """Converte cada pagina do PDF em PNG de alta resolucao (para imprimir como foto)."""
    if pdfium is None:
        raise RuntimeError("Falta instalar: pip install pypdfium2")
    doc = pdfium.PdfDocument(pdf_path)
    outs = []
    for i in range(len(doc)):
        img = doc[i].render(scale=dpi / 72.0).to_pil().convert("RGB")
        suffix = f"_p{i + 1}" if len(doc) > 1 else ""
        out = unique_path(f"{base}{suffix}.png")
        img.save(out, dpi=(dpi, dpi))
        outs.append(out)
    return outs[0]


def process_file(src, paper, margin_mm, fill, log=print, output="PDF", dpi=600, fit="fit"):
    """output: 'PDF' (mantem vetor) ou 'PNG' (imagem de alta resolucao)."""
    ext = os.path.splitext(src)[1].lower()
    base = os.path.splitext(src)[0] + "_sem_borda"
    with tempfile.TemporaryDirectory() as tmp:
        out = unique_path(base + ".pdf") if output == "PDF" else os.path.join(tmp, "saida.pdf")
        if ext in IMG_EXT:
            process_image(src, out, paper, margin_mm, fill, fit, log)
        elif ext == ".pdf":
            process_pdf(src, out, paper, margin_mm, fill, fit, log)
        elif ext in WORD_EXT:
            log("   convertendo Word para PDF...")
            pdf = word_to_pdf(src, tmp)
            process_pdf(pdf, out, paper, margin_mm, fill, fit, log)
        else:
            raise RuntimeError(f"Tipo de arquivo nao suportado: {ext}")
        if output == "PDF":
            return out
        log(f"   gerando imagem PNG {dpi} dpi...")
        return render_pdf_to_png(out, base, dpi)


def make_calibration(out, paper_mm=(210, 297)):
    """Pagina de teste: molduras a 0..8 mm da borda para descobrir o corte da impressora."""
    W, H = paper_mm[1] * MM, paper_mm[0] * MM  # paisagem
    c = canvas.Canvas(out, pagesize=(W, H))
    c.setLineWidth(0.4)
    for d in range(0, 9):
        o = d * MM
        c.setStrokeColorRGB(0, 0, 0) if d % 2 == 0 else c.setStrokeColorRGB(0.85, 0, 0)
        c.rect(o, o, W - 2 * o, H - 2 * o, stroke=1, fill=0)
    c.setFont("Helvetica-Bold", 5)

    def label(x, y, t, col):
        c.setFillColorRGB(1, 1, 1)
        c.rect(x - 4, y - 2.5, 8, 5, stroke=0, fill=1)
        c.setFillColorRGB(*col)
        c.drawCentredString(x, y - 1.7, t)

    for d in range(0, 9):
        o = d * MM
        col = (0, 0, 0) if d % 2 == 0 else (0.85, 0, 0)
        label(W * 0.2 + d * 40, H - o, str(d), col)
        label(W * 0.2 + d * 40, o, str(d), col)
        label(o, H * 0.2 + d * 22, str(d), col)
        label(W - o, H * 0.2 + d * 22, str(d), col)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(W / 2, H / 2 + 40, "PAGINA DE CALIBRACAO - SEM BORDA")
    c.setFont("Helvetica", 11)
    txt = ["Imprima em A4 PAISAGEM, SEM BORDA, em 100% (sem 'ajustar a pagina').",
           "Olhe os 4 lados: ache o MENOR numero cuja moldura aparece INTEIRA nos 4 lados.",
           "Esse numero e quantos mm a impressora corta. Use-o (+0,5) como margem no programa.",
           "Ex.: se a moldura 2 aparece completa e a 1 nao, use margem 2,5 mm."]
    for i, t in enumerate(txt):
        c.drawCentredString(W / 2, H / 2 + 10 - i * 16, t)
    c.showPage()
    c.save()


# ---------------------------------------------------------------------- GUI
def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Sem Borda Perfeita")
    root.geometry("700x720")
    files = []
    q = queue.Queue()

    frm = ttk.Frame(root, padding=12)
    frm.pack(fill="both", expand=True)

    ttk.Label(frm, text="1) Escolha os arquivos (imagem, PDF ou Word):").pack(anchor="w")
    lb = tk.Listbox(frm, height=6)
    lb.pack(fill="x", pady=4)

    def add():
        sel = filedialog.askopenfilenames(
            title="Escolher arquivos",
            filetypes=[("Imagens, PDF e Word",
                        "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.pdf *.doc *.docx *.odt *.rtf"),
                       ("Todos", "*.*")])
        for f in sel:
            files.append(f)
            lb.insert("end", f)

    def clear():
        files.clear()
        lb.delete(0, "end")

    row = ttk.Frame(frm)
    row.pack(fill="x")
    ttk.Button(row, text="Adicionar arquivos...", command=add).pack(side="left")
    ttk.Button(row, text="Limpar lista", command=clear).pack(side="left", padx=6)

    ttk.Label(frm, text="2) Margem de seguranca (mm) - quanto a impressora corta:").pack(anchor="w", pady=(12, 0))
    margin = tk.StringVar(value="3")
    ttk.Spinbox(frm, from_=0, to=15, increment=0.5, textvariable=margin, width=8).pack(anchor="w")

    ttk.Label(frm, text="3) Tamanho do papel:").pack(anchor="w", pady=(10, 0))
    paper = tk.StringVar(value=list(PAPERS)[0])
    ttk.Combobox(frm, textvariable=paper, values=list(PAPERS), state="readonly", width=62).pack(anchor="w")

    ttk.Label(frm, text="4) Ajuste na folha:").pack(anchor="w", pady=(10, 0))
    fitv = tk.StringVar(value=list(FITS)[0])
    ttk.Combobox(frm, textvariable=fitv, values=list(FITS), state="readonly", width=62).pack(anchor="w")

    ttk.Label(frm, text="5) Como preencher a faixa extra do fundo (espelhar / cor da borda):").pack(anchor="w", pady=(10, 0))
    fill = tk.StringVar(value=FILLS[0])
    ttk.Combobox(frm, textvariable=fill, values=FILLS, state="readonly", width=30).pack(anchor="w")

    ttk.Label(frm, text="6) Formato de saida (use PNG se o PDF/Word sair com borda branca):").pack(anchor="w", pady=(10, 0))
    outfmt = tk.StringVar(value="PDF (mantem texto vetorial)")
    ttk.Combobox(frm, textvariable=outfmt, state="readonly", width=40,
                 values=["PDF (mantem texto vetorial)", "Imagem PNG 600 dpi (imprime como foto)"]).pack(anchor="w")

    open_after = tk.BooleanVar(value=True)
    ttk.Checkbutton(frm, text="Abrir o PDF quando terminar", variable=open_after).pack(anchor="w", pady=8)

    log = tk.Text(frm, height=8, state="disabled")
    log.pack(fill="both", expand=True, pady=6)

    def write(msg):
        q.put(msg)

    def pump():
        try:
            while True:
                msg = q.get_nowait()
                log.config(state="normal")
                log.insert("end", msg + "\n")
                log.see("end")
                log.config(state="disabled")
        except queue.Empty:
            pass
        root.after(150, pump)

    def get_margin():
        try:
            return float(margin.get().replace(",", "."))
        except ValueError:
            messagebox.showerror("Margem", "Digite a margem em mm, ex.: 3")
            return None

    def work():
        m = get_margin()
        if m is None:
            return
        if not files:
            messagebox.showinfo("Arquivos", "Adicione ao menos um arquivo.")
            return
        p, f, ft = PAPERS[paper.get()], fill.get(), FITS[fitv.get()]
        fmt = "PNG" if outfmt.get().startswith("Imagem") else "PDF"
        btn.config(state="disabled")

        def job():
            last = None
            for src in list(files):
                write(f"-> {os.path.basename(src)}")
                try:
                    last = process_file(src, p, m, f, log=write, output=fmt, fit=ft)
                    write(f"   OK: {last}")
                except Exception as e:
                    write(f"   ERRO: {e}")
            write("Concluido.")
            btn.config(state="normal")
            if last and open_after.get():
                try:
                    os.startfile(last)  # Windows
                except Exception:
                    pass

        threading.Thread(target=job, daemon=True).start()

    def calib():
        out = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile="calibracao_sem_borda.pdf",
                                           filetypes=[("PDF", "*.pdf")])
        if out:
            make_calibration(out)
            write(f"Pagina de calibracao salva: {out}")
            try:
                os.startfile(out)
            except Exception:
                pass

    row2 = ttk.Frame(frm)
    row2.pack(fill="x")
    btn = ttk.Button(row2, text="GERAR PDF SEM BORDA", command=work)
    btn.pack(side="left")
    ttk.Button(row2, text="Gerar pagina de calibracao", command=calib).pack(side="left", padx=8)

    pump()
    root.mainloop()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if os.path.isfile(a)]
    if args:
        for a in args:
            print("->", a)
            try:
                print("   OK:", process_file(a, "auto", 3.0, "Automatico"))
            except Exception as e:
                print("   ERRO:", e)
        if os.name == "nt":
            input("Pressione Enter para fechar...")
    else:
        run_gui()
