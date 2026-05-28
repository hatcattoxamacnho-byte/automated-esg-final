# Hướng dẫn cài đặt & chạy hoàn chỉnh

## Yêu cầu

- Python 3.10+
- Windows / macOS / Linux

## Bước 1 — Cài dependencies

```bash
cd "Final Projec"
pip install -r requirements.txt
```

## Bước 2 — Kiểm tra dữ liệu

| File / Folder | Bắt buộc |
|---------------|----------|
| `2022csrReport_EN.pdf` | Input báo cáo |
| `gri-content-index-template-2021-download.xlsx` | Template output |
| `Full set of GRI Standards - English/` | **42 PDF chuẩn GRI** (knowledge base) |

## Bước 3 — Build GRI Knowledge Base (lần đầu)

Trích xuất **requirements chính thức** từ PDF GRI:

```bash
python scripts/build_gri_kb.py
```

Output: `config/gri_standards_kb.json` (~136 disclosures có full requirement text)

## Bước 4 — Chạy pipeline

```bash
# Demo nhanh (32 disclosure ESG quan trọng)
python scripts/run_pipeline.py --demo

# Đầy đủ 169 disclosure
python scripts/run_pipeline.py

# Build lại KB từ GRI PDFs
python scripts/run_pipeline.py --rebuild-kb
```

Output trong `data/output/`:

- `gri-content-index-filled_*.xlsx`
- `mapping_report_*.csv`

## Bước 5 — Giao diện web (Streamlit)

**Trên Windows**, nếu gõ `streamlit run app.py` báo *not recognized*, dùng:

```bash
python -m streamlit run app.py
```

(Lỗi đó xảy ra vì `streamlit.exe` nằm trong thư mục Scripts của Python nhưng chưa có trong PATH.)

Mở trình duyệt (thường `http://localhost:8501`) → upload PDF → Run → Download Excel.

## Bước 6 (tùy chọn) — LLM

Tạo file `.env`:

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

Chạy:

```bash
python scripts/run_pipeline.py --llm --demo
```

## Cấu trúc hệ thống hoàn chỉnh

```
PDF Report  +  GRI Standard PDFs (42 files)
        ↓
  gri_standards_kb.json  (official requirements)
        ↓
  Keyword + semantic matching
        ↓
  GRI Content Index Excel (LOCATION column)
```

## Demo cho giáo sư (5 phút)

1. `python scripts/run_pipeline.py --demo`
2. Mở `data/output/gri-content-index-filled_*.xlsx` → cột **LOCATION**
3. Mở PDF trang 45 → tìm RE100 (disclosure 302-4)
4. Mở CSV audit → chứng minh mapping có snippet
