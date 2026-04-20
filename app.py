from flask import Flask, request, render_template, send_file
import pandas as pd
import fitz  # PyMuPDF
import os
import zipfile
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['OUTPUT_FOLDER'] = 'output'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

def lock_pdf(input_path, output_path, password):
    doc = fitz.open(input_path)
    doc.save(output_path, 
             encryption=fitz.PDF_ENCRYPT_AES_256, 
             owner_pw=password, 
             user_pw=password,
             permissions=int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_COPY))
    doc.close()

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # === 1. UPLOAD EXCEL ===
        excel_file = request.files['excel']
        excel_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_filename(excel_file.filename))
        excel_file.save(excel_path)

        # Baca kedua sheet
        df_staff = pd.read_excel(excel_path, sheet_name="Staff")
        df_nonstaff = pd.read_excel(excel_path, sheet_name="Non Staff")
        df = pd.concat([df_staff, df_nonstaff], ignore_index=True)

        # Bersihkan nama kolom
        df.columns = [str(col).strip() for col in df.columns]

        id_col = df.columns[1]      # Kolom B = ID
        date_col = df.columns[3]    # Kolom D = Tanggal Lahir

        # 🔥 PERBAIKAN UTAMA: Ubah kolom tanggal jadi format dd/mm/yyyy
        df[date_col] = pd.to_datetime(df[date_col], errors='coerce', dayfirst=True).dt.strftime('%d/%m/%Y')

        # Buat mapping ID → Password
        password_map = {}
        for _, row in df.iterrows():
            id_val = str(row[id_col]).strip()
            date_val = str(row[date_col]).strip()

            if id_val == '' or id_val.lower() == 'nan' or pd.isna(row[id_col]):
                continue
            if date_val == '' or date_val.lower() == 'nan' or date_val == 'NaT':
                continue

            password = date_val   # sekarang sudah bersih: 06/07/1983
            password_map[id_val] = password

        print(f"✅ Berhasil membuat {len(password_map)} password (format dd/mm/yyyy)")

        # === 2. UPLOAD ZIP PDF ===
        zip_file = request.files['pdf_zip']
        zip_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_filename(zip_file.filename))
        zip_file.save(zip_path)

        extract_dir = os.path.join(app.config['UPLOAD_FOLDER'], 'pdfs')
        os.makedirs(extract_dir, exist_ok=True)
        with zipfile.ZipFile(zip_path, 'r') as z:
            z.extractall(extract_dir)

        # Proses lock
        output_dir = app.config['OUTPUT_FOLDER']
        processed = 0
        for filename in os.listdir(extract_dir):
            if filename.lower().endswith('.pdf'):
                for id_key in password_map.keys():
                    if id_key in filename:
                        input_pdf = os.path.join(extract_dir, filename)
                        output_pdf = os.path.join(output_dir, f"LOCKED_{filename}")
                        pw = password_map[id_key]
                        lock_pdf(input_pdf, output_pdf, pw)
                        processed += 1
                        print(f"🔒 {filename} → password: {pw}")
                        break

        # Buat ZIP hasil
        result_zip = os.path.join(output_dir, 'PDF_Terkunci.zip')
        with zipfile.ZipFile(result_zip, 'w') as z:
            for f in os.listdir(output_dir):
                if f.startswith("LOCKED_") and f.endswith('.pdf'):
                    z.write(os.path.join(output_dir, f), f.replace("LOCKED_", ""))

        print(f"🎉 SELESAI! {processed} PDF berhasil dikunci.")
        return send_file(result_zip, as_attachment=True)

    return render_template('index.html')

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)