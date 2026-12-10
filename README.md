# 🖨️ Sem Borda Perfeita — ED-PRINT

Prepara **imagens, PDFs e documentos Word** para impressão **sem borda**, sem que a impressora corte o conteúdo importante perto da margem. Feito para o dia a dia da **ED-PRINT**.

---

## 🤔 O problema

Na impressão sem borda, a impressora "estoura" a imagem alguns milímetros além do papel para não sobrar friso branco. Tudo o que fica nessa faixa externa **é cortado**: textos, logos e rostos perto da borda somem.

## ✅ A solução

O programa:

1. **encolhe levemente o conteúdo** para ele caber dentro da área segura;
2. **estende o fundo até a borda do papel**, espelhando o padrão da borda, para o papel continuar totalmente coberto, sem friso branco.

Além disso:

- **Imagens** continuam em resolução total.
- **PDFs** mantêm o conteúdo como **vetor** (textos e logos nítidos).
- **Word** é convertido para PDF (não vira imagem) e segue o mesmo caminho.

---

## ✨ Funcionalidades

- Aceita **imagens** (JPG, PNG, BMP, TIFF, WEBP), **PDF** e **Word** (DOC, DOCX, ODT, RTF).
- Processa **vários arquivos de uma vez**.
- **Margem de segurança ajustável** (0 a 15 mm, de 0,5 em 0,5).
- **Tamanhos de papel:** Automático (imagem = A4; PDF e Word = tamanho original), tamanho original, A4, A3, A5, Carta, 10×15, 13×18 e 15×21 cm.
- **Ajuste na folha:**
  - manter proporção (encaixa na área segura e preenche a sobra);
  - esticar até a área segura e preencher só a margem;
  - esticar até a borda do papel (sem preenchimento).
- **Preenchimento do fundo:** automático, espelhar a borda, esticar a cor da borda ou branco.
- **Saída em PDF** (texto vetorial) **ou PNG 600 dpi** (imprime como foto).
- **Página de calibração** para descobrir quantos milímetros a sua impressora corta.
- Abre o PDF automaticamente ao terminar (opcional).
- Nunca sobrescreve: os arquivos prontos são salvos ao lado do original com o final `_sem_borda`.

---

## 💻 Requisitos

- Windows
- [Python 3](https://www.python.org/downloads/) com **"Add python.exe to PATH"** marcado
- Para arquivos Word: **Microsoft Word** ou **[LibreOffice](https://pt.libreoffice.org/)** (gratuito) instalado

As bibliotecas (`pillow`, `numpy`, `pypdf`, `reportlab`, `pypdfium2`, `docx2pdf`) são instaladas automaticamente na primeira vez.

## 🚀 Como usar

1. Baixe ou clone o repositório:
   ```bash
   git clone https://github.com/eduardohro/SemBordaPerfeita---ED-PRINT.git
   ```
2. Dê dois cliques em **`ABRIR_SemBordaPerfeita.bat`**.
3. Na janela:
   1. adicione os arquivos;
   2. defina a margem de segurança;
   3. escolha o tamanho do papel;
   4. escolha o ajuste na folha;
   5. escolha o preenchimento do fundo;
   6. escolha o formato de saída.
4. Clique em **GERAR PDF SEM BORDA**.

> 💡 Dica: arraste arquivos em cima do `ABRIR_SemBordaPerfeita.bat` para processá-los direto, sem abrir a janela (margem de 3 mm).

### Pelo terminal

```bash
python SemBordaPerfeita.py                  # abre a janela
python SemBordaPerfeita.py foto.jpg doc.pdf # processa direto (margem 3 mm)
```

## 📏 Calibrando a impressora

1. Clique em **Gerar página de calibração**.
2. Imprima em **A4 paisagem, sem borda, em 100%** (sem "ajustar à página").
3. Veja qual é a primeira moldura que aparece **completa**: esse é o número de milímetros que a impressora corta.
4. Use esse número **+ 0,5** como margem no programa.

Exemplo: se a moldura 2 aparece completa e a 1 não, use margem **2,5 mm**.

> Se o PDF ou o Word ainda sair com borda branca na impressão, escolha a saída **PNG 600 dpi**.

## 🛠️ Tecnologias

- Python + Tkinter (interface)
- [Pillow](https://python-pillow.org/) e [NumPy](https://numpy.org/) — imagens e extensão do fundo
- [pypdf](https://pypdf.readthedocs.io/) — transformação vetorial dos PDFs
- [ReportLab](https://www.reportlab.com/) — geração do PDF e da página de calibração
- [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) — renderização em PNG
- [docx2pdf](https://github.com/AlJohri/docx2pdf) / LibreOffice — conversão de Word

## 📁 Estrutura

```
SemBordaPerfeita---ED-PRINT/
├── SemBordaPerfeita.py          # programa (janela e linha de comando)
├── ABRIR_SemBordaPerfeita.bat   # instala o que falta e abre o programa
└── README.md
```

## 👤 Autor

**Eduardo** — Engenheiro de Software · [@eduardohro](https://github.com/eduardohro)

Desenvolvido para uso na **ED-PRINT**.
