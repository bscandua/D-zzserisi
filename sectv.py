import os
import json
import math
import base64
import requests
from pathlib import Path
from collections import Counter
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# 1. Tanımlamalar ve Sabitler
URLS = {
    "keys.bin": "https://github.com/swx-psd/m3u-excrator/releases/download/latest/keys.bin",
    "ardaspor.m3u": "https://github.com/swx-psd/m3u-excrator/releases/download/latest/ardaspor.m3u",
    "mahsunsports.m3u": "https://github.com/swx-psd/m3u-excrator/releases/download/latest/mahsunsports.m3u",
    "patronsports.m3u": "https://github.com/swx-psd/m3u-excrator/releases/download/latest/patronsports.m3u"
}

MASTER_KEY = bytes.fromhex("df361465ce8f176a05d7ee7bcb7d7486423e887c54bd20a87fbb9b3cbcf3438d")
OUT_DIR = Path("/content/inceleme_sonuclari")
OUT_DIR.mkdir(exist_ok=True)

# 2. Dosyaları İndirme İşlemi
print("=== DOSYALAR İNDİRİLİYOR ===")
for name, url in URLS.items():
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        (OUT_DIR / name).write_bytes(r.content)
        print(f"[+] {name} başarıyla indirildi ({len(r.content)} bayt).")
    except Exception as e:
        print(f"[-] {name} indirilirken hata oluştu: {e}")

# 3. keys.bin Çözülerek Anahtar Deposunun Elde Edilmesi
print("\n=== ANAHTAR DEPOSU ÇÖZÜLÜYOR (keys.bin) ===")
keys_bin_path = OUT_DIR / "keys.bin"
if keys_bin_path.exists():
    try:
        raw_keys_data = keys_bin_path.read_bytes()
        lines_keys = raw_keys_data.splitlines()
        
        if lines_keys[0].startswith(b"SECTV-KEYS1"):
            # İkinci satır base64 payload verisini içeriyor
            keys_b64 = lines_keys[1]
            raw_enc_keys = base64.b64decode(keys_b64)
            
            iv, ct = raw_enc_keys[:12], raw_enc_keys[12:]
            decrypted_keys_json = AESGCM(MASTER_KEY).decrypt(iv, ct, b"SECTV-KEYS1")
            keys_store = json.loads(decrypted_keys_json.decode("utf-8"))
            print("[+] Anahtarlar başarıyla çözüldü:")
            print(json.dumps(keys_store, indent=2))
        else:
            print("[-] Geçersiz keys.bin başlığı veya formatı.")
            keys_store = None
    except Exception as e:
        print("[-] Anahtar deposu çözülürken hata oluştu:", e)
        keys_store = None
else:
    print("[-] keys.bin bulunamadı!")
    keys_store = None

# 4. M3U Oynatma Listelerinin Deşifre Edilmesi
if keys_store:
    print("\n=== M3U DOSYALARI DEŞİFRE EDİLİYOR ===")
    for m3u_path in OUT_DIR.glob("*.m3u"):
        print(f"\n>>> {m3u_path.name} inceleniyor...")
        raw_m3u = m3u_path.read_bytes()
        lines = raw_m3u.splitlines()
        
        if len(lines) >= 3 and lines[0].startswith(b"SECTV-ENC1"):
            kid = lines[1].decode("utf-8").strip()
            print(f"    Bulunan Key ID (kid): {kid}")
            
            if kid in keys_store["anahtarlar"]:
                try:
                    # Base64 şifreli veriyi çözme
                    kid_key = base64.b64decode(keys_store["anahtarlar"][kid])
                    enc_data_b64 = b"".join(lines[2:])
                    raw_enc = base64.b64decode(enc_data_b64)
                    
                    iv, ct = raw_enc[:12], raw_enc[12:]
                    
                    # AES-GCM Deşifreleme
                    decrypted = AESGCM(kid_key).decrypt(iv, ct, f"SECTV-ENC1|{kid}".encode())
                    plaintext_m3u = decrypted.decode("utf-8")
                    
                    # Çözülmüş dosyayı kaydetme
                    output_file = OUT_DIR / f"{m3u_path.stem}_cozulmus.m3u"
                    output_file.write_text(plaintext_m3u, encoding="utf-8")
                    
                    print(f"    [+] Başarılı! Çözülen içerik kaydedildi: {output_file.name}")
                    print("    İlk 2 satır önizleme:")
                    print("    " + "\n    ".join(plaintext_m3u.splitlines()[:2]))
                except Exception as e:
                    print("    [-] Şifre çözme hatası:", e)
            else:
                print(f"    [-] Hata: Anahtar deposunda {kid} kimliğine ait bir anahtar bulunamadı.")
        else:
            print("    [-] Dosya şifreli SECTV-ENC1 formatında değil veya eksik satırlı.")
