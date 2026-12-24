# Angkor Save – Video Downloader & MP3 Converter

**Angkor Save** ជាកម្មវិធី Web App & PWA (Installable Mobile App) ភាសាខ្មែរ/អង់គ្លេស សម្រាប់ទាញយកវីដេអូ និងបម្លែង MP3 ដោយផ្ទាល់ទៅក្នុងទូរស័ព្ទ និងកុំព្យូទ័រ សម្រាប់មាតិកាដែលអ្នកប្រើមានសិទ្ធិទាញយក ឬត្រូវបានអនុញ្ញាតដោយម្ចាស់មាតិកា និងលក្ខខណ្ឌរបស់វេទិកា។

## មុខងារសំខាន់ៗ (Features)
- **YouTube Long Videos & YouTube Shorts**: ទាញយក MP4 កម្រិត `360p`, `480p`, `720p`, `1080p`
- **TikTok Videos**: ទាញយកវីដេអូ MP4 គុណភាព 360p–1080p
- **Convert to MP3**: បម្លែង YouTube, Shorts និង TikTok ទៅជា MP3 (`128 / 192 / 320 kbps`)
- **Copy & Paste URL**: បិទភ្ជាប់ ចម្លង និងសម្អាតតំណភ្ជាប់ដោយស្វ័យប្រវត្តិ រួមទាំងអត្ថបទចែករំលែកពី TikTok
- **Download History**: រក្សាទុកប្រវត្តិការទាញយកក្នុងឧបករណ៍ មានប្រអប់ស្វែងរក និងតម្រងតាមប្រភេទ
- **Save to Phone & PWA**: គាំទ្រការរក្សាទុកឯកសារដោយផ្ទាល់ទៅទូរស័ព្ទ (iOS Files / Photos Share & Android Downloads) និងដំឡើងជា App លើអេក្រង់ទូរស័ព្ទ
- **Khmer-first Bilingual UI + Dark Mode**: ភាសាខ្មែរ (លំនាំដើម) និង English

---

## របៀបបើកឱ្យគេចូលប្រើជាសាធារណៈ (Public Hosting & Deployment)

### ជម្រើសទី ១៖ Cloud Hosting (Render / Railway / Fly.io) — ងាយស្រួលបំផុត
1. [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/pppheap555-jpg/angkor-save)
2. **Render.com**: ចុចប៊ូតុង Deploy ខាងលើ ឬភ្ជាប់ GitHub repo `pppheap555-jpg/angkor-save` ដោយប្រើ `render.yaml` / `Dockerfile` -> ទទួលបានតំណ `https://...onrender.com`។
3. **Fly.io** (ស្ថានីយ Singapore `sin` ជិតកម្ពុជា):
   ```bash
   fly launch --copy-config
   fly deploy
   ```
4. **Railway.app**: ភ្ជាប់ GitHub repo ជាមួយ `railway.json` & `Dockerfile` ហើយបើក Public Domain។

### ជម្រើសទី ២៖ VPS / Docker ផ្ទាល់ខ្លួន
```bash
docker compose up -d --build
```
បន្ទាប់មកភ្ជាប់ Domain និង HTTPS (តាមរយៈ Cloudflare Tunnel, Caddy ឬ Nginx + Certbot) ដើម្បីឱ្យអ្នកប្រើលើទូរស័ព្ទអាចបើក និងដំឡើង PWA បាន។

### ជម្រើសទី ៣៖ បើកប្រើផ្ទាល់លើម៉ាស៊ីន/បណ្តាញ Wi-Fi ផ្ទាល់ខ្លួន
```bash
chmod +x start.sh
./start.sh
```
*(ចំណាំ៖ ប្រសិនបើដំណើរការលើ Cloud Datacenter IP ហើយ YouTube ស្នើសុំការផ្ទៀងផ្ទាត់គណនី អ្នកគ្រប់គ្រង Server អាចកំណត់ `ANGKOR_SAVE_COOKIES_FILE` សម្រាប់គណនីដែលអនុញ្ញាតត្រឹមត្រូវ ឬដំណើរការលើម៉ាស៊ីនបណ្តាញផ្ទាល់ខ្លួន។)*
