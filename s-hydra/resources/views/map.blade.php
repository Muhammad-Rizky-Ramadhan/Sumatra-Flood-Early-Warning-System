<!DOCTYPE html>
<html lang="id">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Peta Risiko Hidrometeorologi Sumatra</title>

    <!-- Leaflet CSS -->
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />

    <style>
        html,
        body {
            height: 100%;
            margin: 0;
            font-family: Arial, sans-serif;
        }

        body {
            display: flex;
            flex-direction: column;
        }

        #map {
            flex: 1;
            width: 100%;
            position: relative;
            z-index: 0;
        }

        /* =========== LEGEND =========== */
        .legend {
            background: white;
            padding: 12px 16px;
            line-height: 24px;
            color: #333;
            box-shadow: 0 0 8px rgba(0, 0, 0, 0.3);
            border-radius: 8px;
            font-size: 13px;
        }

        .legend i {
            width: 16px;
            height: 16px;
            float: left;
            margin-right: 8px;
            margin-top: 3px;
            border-radius: 3px;
        }

        /* =========== KOTAK TANGGAL DATA (kiri atas peta) =========== */
        .time-box {
            background: white;
            padding: 8px 12px;
            line-height: 1.35;
            color: #333;
            box-shadow: 0 0 8px rgba(0, 0, 0, 0.3);
            border-radius: 8px;
            font-size: 12px;
        }

        .time-box .time-label {
            color: #6b7280;
            font-size: 11px;
        }

        .time-box .time-main {
            font-size: 15px;
            font-weight: 700;
            color: #1d4ed8;
        }

        /* Penanda kalau yang tampil data arsip, bukan data terbaru */
        .time-box .time-badge {
            display: inline-block;
            margin-bottom: 3px;
            padding: 1px 8px;
            border-radius: 10px;
            background: #f59e0b;
            color: #fff;
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 0.5px;
        }

        /* =========== TOMBOL PILIH DATA (kiri bawah): Realtime / 26 Nov =========== */
        .mode-switch {
            display: flex;
            background: #fff;
            border-radius: 8px;
            box-shadow: 0 0 8px rgba(0, 0, 0, 0.3);
            overflow: hidden;
        }

        .mode-switch button {
            border: none;
            background: #fff;
            color: #374151;
            padding: 9px 14px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
        }

        .mode-switch button + button {
            border-left: 1px solid #e5e7eb;
        }

        .mode-switch button:hover {
            background: #eff6ff;
        }

        .mode-switch button.active {
            background: #1d4ed8;
            color: #fff;
        }

        .mode-switch button:disabled {
            cursor: wait;
            opacity: 0.7;
        }

        /* =========== HEADER =========== */
        .header {
            height: 64px;
            flex-shrink: 0;
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 20px;
            background: #3fb8dd;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
            position: relative;
            z-index: 1000;
        }

        .brand {
            display: flex;
            flex-direction: column;
            align-items: flex-start;
            gap: 4px;
            line-height: 1.1;
        }

        .brand-title {
            font-size: 26px;
            font-weight: 800;
            color: #fff;
            letter-spacing: 1px;
        }

        .menu-btn {
            width: 42px;
            height: 42px;
            border: 1px solid #e5e7eb;
            background: #fff;
            border-radius: 10px;
            font-size: 22px;
            color: #1d4ed8;
            cursor: pointer;
        }

        .menu-btn:hover {
            background: #eff6ff;
        }

        @media (max-width: 600px) {
            .brand-sub {
                display: none;
            }
        }

        /* =========== SIDEBAR =========== */
        .sidebar-overlay {
            position: fixed;
            inset: 0;
            background: rgba(0, 0, 0, 0.4);
            opacity: 0;
            visibility: hidden;
            transition: opacity 0.25s;
            z-index: 1500;
        }

        .sidebar-overlay.show {
            opacity: 1;
            visibility: visible;
        }

        .sidebar {
            position: fixed;
            top: 0;
            right: 0;
            height: 100%;
            width: 280px;
            max-width: 85%;
            background: #fff;
            box-shadow: -4px 0 20px rgba(0, 0, 0, 0.25);
            transform: translateX(100%);
            transition: transform 0.3s ease;
            z-index: 1600;
            display: flex;
            flex-direction: column;
        }

        .sidebar.show {
            transform: translateX(0);
        }

        .sidebar-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 18px 20px;
            border-bottom: 1px solid #e5e7eb;
            font-weight: 700;
            font-size: 18px;
            color: #1d4ed8;
        }

        .sidebar-close {
            border: none;
            background: none;
            font-size: 26px;
            cursor: pointer;
            color: #6b7280;
        }

        .sidebar-menu {
            list-style: none;
            margin: 0;
            padding: 8px 0;
        }

        .sidebar-menu a {
            display: block;
            padding: 14px 24px;
            color: #374151;
            text-decoration: none;
            font-size: 15px;
            border-left: 4px solid transparent;
        }

        .sidebar-menu a:hover,
        .sidebar-menu a.active {
            background: #eff6ff;
            color: #1d4ed8;
            border-left-color: #1d4ed8;
        }

        /* =========== POPUP INFORMASI =========== */
        .modal-overlay {
            position: fixed;
            inset: 0;
            background: rgba(0, 0, 0, 0.45);
            display: none;
            align-items: center;
            justify-content: center;
            z-index: 2000;
            padding: 16px;
        }

        .modal-overlay.show {
            display: flex;
        }

        .modal-box {
            background: #fff;
            border-radius: 12px;
            max-width: 520px;
            width: 100%;
            max-height: 90vh;
            overflow-y: auto;
            padding: 28px 32px 24px;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.35);
            text-align: center;
            color: #333;
        }

        .modal-box h2 {
            margin: 0 0 16px;
            font-size: 24px;
            color: #374151;
            letter-spacing: 1px;
        }

        .modal-box p {
            margin: 0 0 12px;
            font-size: 14.5px;
            line-height: 1.6;
        }

        .modal-box .modal-note {
            font-size: 13px;
            color: #6b7280;
        }

        .modal-btn {
            margin-top: 12px;
            background: #22C55E;
            color: #fff;
            border: none;
            border-radius: 8px;
            padding: 10px 36px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
        }

        .modal-btn:hover {
            background: #16a34a;
        }

        /* Tombol di kontrol Leaflet (info & home) */
        .ctrl-btn {
            background: #fff;
            width: 34px;
            height: 34px;
            line-height: 34px;
            text-align: center;
            font-weight: bold;
            font-size: 18px;
            font-family: Georgia, serif;
            color: #374151;
            text-decoration: none;
            display: block;
            cursor: pointer;
        }

        /* =========== PANEL WILAYAH BAHAYA (kiri atas, di bawah tanggal) =========== */
        .hazard-panel {
            width: 270px;
            max-width: 80vw;
            background: #fff;
            border-radius: 8px;
            box-shadow: 0 0 8px rgba(0, 0, 0, 0.3);
            color: #333;
            font-size: 13px;
            overflow: hidden;
        }

        .hazard-panel .hp-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 9px 12px;
            background: #f3f4f6;
            font-weight: 700;
            color: #374151;
            cursor: pointer;
            user-select: none;
        }

        .hazard-panel .hp-count {
            background: #C81E1E;
            color: #fff;
            font-size: 12px;
            font-weight: 600;
            border-radius: 10px;
            padding: 1px 9px;
        }

        .hazard-panel .hp-body {
            max-height: calc(100vh - 320px);
            overflow-y: auto;
        }

        .hazard-panel.collapsed .hp-body {
            display: none;
        }

        .hp-group {
            position: sticky;
            top: 0;
            background: #fff;
            padding: 7px 12px 5px;
            font-size: 12px;
            font-weight: 700;
            border-bottom: 1px solid #e5e7eb;
        }

        .hp-item {
            padding: 7px 12px;
            border-left: 5px solid #ccc;
            border-bottom: 1px solid #f0f0f0;
            line-height: 1.35;
            cursor: pointer;
        }

        .hp-item:hover {
            background: #eff6ff;
        }

        .hp-item .hp-prov {
            color: #6b7280;
            font-size: 11px;
            margin-left: 6px;
        }

        .hp-item small {
            display: block;
            color: #6b7280;
        }

        .hp-empty {
            padding: 12px;
            color: #6b7280;
        }

        /* =========== TOMBOL EXPORT PDF =========== */
        .hazard-panel .hp-foot {
            padding: 8px 10px;
            border-top: 1px solid #e5e7eb;
            background: #fff;
        }

        .hazard-panel.collapsed .hp-foot {
            display: none;
        }

        .hazard-panel .hp-btn {
            width: 100%;
            padding: 8px;
            border: none;
            border-radius: 6px;
            background: #1d4ed8;
            color: #fff;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
        }

        .hazard-panel .hp-btn:hover { background: #1e40af; }
        .hazard-panel .hp-btn:disabled { background: #9ca3af; cursor: wait; }
    </style>
</head>

<body>

    <!-- =========== HEADER =========== -->
    <header class="header">
        <div class="brand">
            <span class="brand-title">Hydrometeorological Hazards Alert in Sumatra</span>
        </div>
        <button class="menu-btn" id="menuBtn" title="Menu">&#9776;</button>
    </header>

    <div id="map"></div>

    <!-- =========== SIDEBAR =========== -->
    <div class="sidebar-overlay" id="sidebarOverlay"></div>

    <aside class="sidebar" id="sidebar">
        <div class="sidebar-header">
            <span>Menu</span>
            <button class="sidebar-close" id="sidebarClose">&times;</button>
        </div>
        <ul class="sidebar-menu">
            <li><a href="#" class="active" data-page="beranda">Beranda</a></li>
            <li><a href="#" data-page="info">Informasi</a></li>
            <li><a href="#" data-page="disclaimer">Disclaimer</a></li>
        </ul>
    </aside>

    <!-- =========== POPUP =========== -->
    <div id="infoModal" class="modal-overlay">
        <div class="modal-box">
            <h2 id="modalTitle">INFORMASI</h2>
            <div id="modalBody"></div>
            <button class="modal-btn" id="modalOk">OK</button>
        </div>
    </div>

    <!-- Leaflet JS -->
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"></script>
    <script>if (window.jspdf && !window.jsPDF) { window.jsPDF = window.jspdf.jsPDF; }</script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js"></script>

    <script>
        /* =========================
           API KEY CARTO (dari .env lewat config/services.php)
        ========================= */
        var CARTO_KEY = @json(config('services.carto.key'));
        var KEY_PARAM = CARTO_KEY ? ('?key=' + CARTO_KEY) : '';

        var CARTO_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, ' +
                         '&copy; <a href="https://carto.com/attributions">CARTO</a>';

        /* =========================
           SUMBER DATA & PENGATURAN AUTO-REFRESH
        ========================= */
        var SUMBER = {
            realtime: {
                risk:   '/data/sumatra_risk.geojson',
                hazard: '/data/hazard_regions.json'
            },
            arsip: {
                risk:   '/data/sumatra_risk_20251126.geojson',
                hazard: '/data/hazard_regions_20251126.json'
            }
        };

        // Seberapa sering halaman mengecek apakah data di server sudah berganti
        var INTERVAL_CEK_MS = 30 * 60 * 1000;   // 30 menit

        var modeSekarang = 'realtime';  // 'realtime' atau 'arsip'
        var modeSibuk = false;          // true saat sedang memuat data (cegah klik ganda)
        var riskLayer = null;           // layer pixel risiko yang sedang tampil
        var hazardData = null;          // isi hazard_regions.json yang sedang tampil
        var currentRef = null;          // penanda data yang sedang tampil (reference_datetime)
        var terakhirCek = Date.now();   // kapan terakhir mengecek pembaruan

        /* =========================
           INIT MAP
        ========================= */
        var map = L.map('map', {
            zoomControl: false,   // ditambah manual di bawah kotak tanggal
            attributionControl: true,
            preferCanvas: true
        });

        /* =========================
           BATASI KE SUMATRA
        ========================= */
        var bounds = L.latLngBounds(
            [-6.0, 95.0],
            [5.8, 109.5]
        );

        map.fitBounds(bounds);
        map.setMaxBounds(bounds.pad(0.1));
        map.setMinZoom(6);
        map.setMaxZoom(14);

        /* =========================
           PANE (urutan layer)
           200 basemap < 300 grid < 330 batas < 340 jalan < 350 label < 700 popup
        ========================= */
        map.createPane('riskPane');
        map.getPane('riskPane').style.zIndex = 300;

        map.createPane('boundaryPane');
        map.getPane('boundaryPane').style.zIndex = 330;
        map.getPane('boundaryPane').style.pointerEvents = 'none';

        map.createPane('roadPane');
        map.getPane('roadPane').style.zIndex = 340;
        map.getPane('roadPane').style.pointerEvents = 'none';

        map.createPane('labelPane');
        map.getPane('labelPane').style.zIndex = 350;
        map.getPane('labelPane').style.pointerEvents = 'none';

        /* =========================
           1. BASEMAP: CARTO Voyager tanpa label
        ========================= */
        L.tileLayer(
            'https://{s}.basemaps.cartocdn.com/rastertiles/voyager_nolabels/{z}/{x}/{y}.png' + KEY_PARAM, {
                attribution: CARTO_ATTR,
                subdomains: 'abcd',
                maxZoom: 20,
                crossOrigin: true
            }
        ).addTo(map);

        /* =========================
           WARNA (5 level)
        ========================= */
        function getColor(status) {
            if (status === 0) return "#1EDB6B"; // Aman
            if (status === 1) return "#FFC400"; // Waspada
            if (status === 2) return "#FF3B3B"; // Bahaya L1
            if (status === 3) return "#C81E1E"; // Bahaya L2
            if (status === 4) return "#8B3A0F"; // Bahaya L3
            return "#bdc3c7";
        }

        function getFillOpacity(status) {
            if (status === 0) return 0.8;
            if (status === 1) return 0.8;
            return 0.85;
        }

        /* =========================
           FORMAT TANGGAL & JAM
        ========================= */
        var BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
                     'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];

        // "2025-11-26" (atau "2025-11-26T02:30:00") -> "26 November 2025"
        function formatTanggal(iso) {
            var p = String(iso || '').match(/(\d+)-(\d+)-(\d+)/);
            if (!p) return iso;
            return parseInt(p[3], 10) + ' ' + BULAN[parseInt(p[2], 10) - 1] + ' ' + p[1];
        }

        // "2026-11-22T02:30:00" -> "02:30" (kosong kalau datanya tidak punya jam)
        function formatJam(iso) {
            var p = String(iso || '').match(/T(\d{2}):(\d{2})/);
            return p ? (p[1] + ':' + p[2]) : '';
        }

        // Penanda data: dipakai untuk membandingkan "data di server" dengan "data yang tampil"
        function kunciRef(obj) {
            return obj ? (obj.reference_datetime || obj.reference_date || null) : null;
        }

        /* =========================
           KOTAK TANGGAL DATA (kiri atas)
        ========================= */
        var timeBox = L.control({ position: 'topleft' });

        timeBox.onAdd = function () {
            this._div = L.DomUtil.create('div', 'time-box');
            this._div.innerHTML = '<span class="time-label">Memuat tanggal data...</span>';
            return this._div;
        };

        timeBox.update = function (meta, mode) {
            if (!meta || !meta.reference_date) return;

            var html = '';
            if (mode === 'arsip') {
                html += '<div class="time-badge">DATA ARSIP</div>';
            }
            html += '<div class="time-main">' + formatTanggal(meta.reference_date) + '</div>';

            var jam = formatJam(meta.reference_datetime);
            if (jam) {
                html += '<div class="time-label">Data terakhir: ' + jam + ' WIB</div>';
            }
            this._div.innerHTML = html;
        };

        timeBox.addTo(map);

        // Zoom di kanan atas (kiri atas dipakai kotak tanggal + panel wilayah bahaya)
        L.control.zoom({ position: 'topright' }).addTo(map);

        /* =========================
           PANEL WILAYAH BAHAYA + EXPORT PDF (kiri atas, di bawah kotak tanggal)
        ========================= */
        var HAZARD_GROUPS = [
            { status: 4, label: 'Hazard Level 3', color: '#8B3A0F' },
            { status: 3, label: 'Hazard Level 2', color: '#C81E1E' },
            { status: 2, label: 'Hazard Level 1', color: '#FF3B3B' }
        ];
        var LEVEL_EN = { 2: 'Hazard Level 1', 3: 'Hazard Level 2', 4: 'Hazard Level 3' };
        var LEVEL_RGB = { 2: [255, 59, 59], 3: [200, 30, 30], 4: [139, 58, 15] };

        // Amankan teks sebelum dimasukkan ke HTML
        function esc(s) {
            return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
                return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
            });
        }

        var hazardPanel = L.control({ position: 'topleft' });

        hazardPanel.onAdd = function () {
            var div = L.DomUtil.create('div', 'hazard-panel');
            div.innerHTML =
                '<div class="hp-head"><span>Wilayah Bahaya</span>' +
                '<span class="hp-count" id="hpCount">...</span></div>' +
                '<div class="hp-body" id="hpBody"><div class="hp-empty">Memuat daftar...</div></div>' +
                '<div class="hp-foot"><button type="button" class="hp-btn" id="hpExport">Export PDF</button></div>';

            // supaya klik & scroll di panel tidak menggeser/zoom peta
            L.DomEvent.disableClickPropagation(div);
            L.DomEvent.disableScrollPropagation(div);

            // klik judul = buka/tutup panel
            div.querySelector('.hp-head').addEventListener('click', function () {
                div.classList.toggle('collapsed');
            });

            // tombol export PDF
            div.querySelector('#hpExport').addEventListener('click', exportPDF);

            // klik item = zoom ke kab/kota tersebut (dipasang SEKALI, membaca hazardData terbaru)
            div.querySelector('#hpBody').addEventListener('click', function (e) {
                var el = e.target.closest('.hp-item');
                if (!el || !hazardData) return;
                var r = hazardData.regions[el.getAttribute('data-i')];
                if (r) map.fitBounds(r.bounds, { maxZoom: 10 });
            });

            // di layar HP, mulai dalam keadaan tertutup
            if (window.innerWidth < 600) div.classList.add('collapsed');

            return div;
        };

        hazardPanel.addTo(map);

        // Isi ulang daftar wilayah bahaya (d = isi hazard_regions.json, atau null kalau tidak ada)
        function renderPanel(d) {
            var body = document.getElementById('hpBody');
            var count = document.getElementById('hpCount');

            if (!d || !d.regions) {
                count.textContent = '-';
                body.innerHTML = '<div class="hp-empty">Daftar wilayah belum tersedia.</div>';
                return;
            }

            count.textContent = d.total;

            if (!d.regions.length) {
                body.innerHTML = '<div class="hp-empty">Tidak ada kab/kota yang terdeteksi bahaya.</div>';
                return;
            }

            var html = '';
            HAZARD_GROUPS.forEach(function (g) {
                var items = d.regions.filter(function (r) { return r.status === g.status; });
                if (!items.length) return;

                html += '<div class="hp-group" style="color:' + g.color + '">' +
                        g.label + ' (' + items.length + ')</div>';

                items.forEach(function (r) {
                    var i = d.regions.indexOf(r);
                    html += '<div class="hp-item" data-i="' + i + '" style="border-left-color:' + g.color + '">' +
                            '<b>' + esc(r.kabkota) + '</b>' +
                            '<span class="hp-prov">' + esc(r.provinsi) + '</span>' +
                            '<small>' + Math.round(r.rain_max) + ' mm / ' + r.duration_h + ' jam · ' +
                            r.hazard_pct + '% wilayah</small></div>';
                });
            });
            body.innerHTML = html;
        }

        /* =========================
           EXPORT PDF
        ========================= */
        async function exportPDF() {
            var d = hazardData;
            if (!d) { alert('Data wilayah bahaya belum termuat.'); return; }
            if (typeof html2canvas === 'undefined' || !window.jspdf) {
                alert('Library PDF belum termuat. Cek koneksi internet lalu muat ulang halaman.');
                return;
            }

            var btn = document.getElementById('hpExport');
            var oldCenter = map.getCenter();
            var oldZoom = map.getZoom();
            btn.disabled = true;
            btn.textContent = 'Menyiapkan PDF...';

            try {
                // 1. Kembali ke tampilan seluruh Sumatra, tunggu tile peta selesai dimuat
                map.closePopup();
                map.fitBounds(bounds, { animate: false });
                await new Promise(function (resolve) { setTimeout(resolve, 2000); });

                // 2. Foto peta (panel & tombol disembunyikan, legend & tanggal ikut)
                var canvas = await html2canvas(document.getElementById('map'), {
                    useCORS: true,
                    backgroundColor: '#ffffff',
                    scale: 1.5,
                    ignoreElements: function (el) {
                        return el.classList &&
                            (el.classList.contains('hazard-panel') ||
                             el.classList.contains('leaflet-bar') ||
                             el.classList.contains('mode-switch'));
                    }
                });
                var imgData = canvas.toDataURL('image/jpeg', 0.92);

                // 3. Susun PDF (A4 portrait)
                var jsPDF = window.jspdf.jsPDF;
                var doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
                if (typeof doc.autoTable !== 'function') throw new Error('Plugin tabel PDF belum termuat');

                var W = doc.internal.pageSize.getWidth();
                var H = doc.internal.pageSize.getHeight();
                var M = 14;

                // Header biru
                doc.setFillColor(63, 184, 221);
                doc.rect(0, 0, W, 22, 'F');
                doc.setTextColor(255, 255, 255);
                doc.setFont('helvetica', 'bold');
                doc.setFontSize(18);
                doc.text('Hydrometeorological Hazards Alert in Sumatra', M, 11, { baseline: 'middle' });

                // Judul
                var jam = formatJam(d.reference_datetime);
                var teksTanggal = 'Tanggal data: ' + formatTanggal(d.reference_date) +
                                  (jam ? ', ' + jam + ' WIB' : '') +
                                  (modeSekarang === 'arsip' ? ' (data arsip)' : '');

                doc.setTextColor(40, 40, 40);
                doc.setFont('helvetica', 'bold');
                doc.setFontSize(13);
                doc.text('Laporan Wilayah Berisiko Banjir', M, 32);
                doc.setFont('helvetica', 'normal');
                doc.setFontSize(10);
                doc.text(teksTanggal, M, 38);
                doc.text('Dibuat: ' + new Date().toLocaleString('id-ID'), M, 43);

                // Gambar peta (dijaga supaya tidak lebih tinggi dari 110 mm)
                var imgY = 48;
                var imgW = W - 2 * M;
                var imgH = imgW * canvas.height / canvas.width;
                if (imgH > 110) {
                    imgH = 110;
                    imgW = imgH * canvas.width / canvas.height;
                }
                var imgX = (W - imgW) / 2;
                doc.addImage(imgData, 'JPEG', imgX, imgY, imgW, imgH);
                doc.setDrawColor(200, 200, 200);
                doc.rect(imgX, imgY, imgW, imgH);

                var y = imgY + imgH + 8;

                // Ringkasan jumlah per level
                var cnt = { 2: 0, 3: 0, 4: 0 };
                d.regions.forEach(function (r) { cnt[r.status] = (cnt[r.status] || 0) + 1; });
                doc.setFontSize(10);
                doc.setTextColor(40, 40, 40);

                if (!d.regions.length) {
                    doc.text('Tidak ada kab/kota yang terdeteksi bahaya pada tanggal ini.', M, y);
                } else {
                    doc.text('Total ' + d.total + ' kab/kota terdeteksi bahaya (Level 3: ' + cnt[4] +
                             ', Level 2: ' + cnt[3] + ', Level 1: ' + cnt[2] + ')', M, y);

                    // Tabel daftar kab/kota
                    var rows = d.regions.map(function (r, i) {
                        return [i + 1, r.kabkota, r.provinsi, LEVEL_EN[r.status],
                                Math.round(r.rain_max), r.duration_h, r.hazard_pct + '%'];
                    });

                    doc.autoTable({
                        startY: y + 4,
                        head: [['No', 'Kabupaten/Kota', 'Provinsi', 'Level', 'Hujan maks (mm)', 'Durasi (jam)', 'Wilayah bahaya']],
                        body: rows,
                        theme: 'grid',
                        styles: { fontSize: 8.5, cellPadding: 2 },
                        headStyles: { fillColor: [63, 184, 221], textColor: 255 },
                        columnStyles: {
                            0: { halign: 'center', cellWidth: 10 },
                            4: { halign: 'right' },
                            5: { halign: 'right' },
                            6: { halign: 'right' }
                        },
                        margin: { left: M, right: M, bottom: 20 },
                        didParseCell: function (data) {
                            // kolom "Level" diberi warna sesuai legend peta
                            if (data.section === 'body' && data.column.index === 3) {
                                var st = d.regions[data.row.index].status;
                                data.cell.styles.fillColor = LEVEL_RGB[st];
                                data.cell.styles.textColor = 255;
                                data.cell.styles.fontStyle = 'bold';
                            }
                        }
                    });
                }

                // Footer di setiap halaman
                var total = doc.internal.getNumberOfPages();
                for (var p = 1; p <= total; p++) {
                    doc.setPage(p);
                    doc.setFont('helvetica', 'normal');
                    doc.setFontSize(8);
                    doc.setTextColor(120, 120, 120);
                    doc.text('Produk penelitian, bukan peringatan resmi. Data: NASA GPM IMERG Early Run. Rujukan resmi: BMKG dan BNPB.', M, H - 9);
                    doc.text('Halaman ' + p + ' / ' + total, W - M, H - 9, { align: 'right' });
                }

                doc.save('Laporan_Wilayah-Bahaya_' + d.reference_date + '.pdf');

            } catch (err) {
                console.error('Gagal membuat PDF:', err);
                alert('Gagal membuat PDF: ' + err.message);
            } finally {
                // kembalikan tampilan peta & tombol seperti semula
                map.setView(oldCenter, oldZoom, { animate: false });
                btn.disabled = false;
                btn.textContent = 'Export PDF';
            }
        }

        /* =========================
           2. GRID RISIKO + DAFTAR WILAYAH
              (dimuat ulang saat data berganti / mode diganti)
        ========================= */
        var STATUS_LABEL_EN = ["Safe", "Warning", "Hazard Level 1", "Hazard Level 2", "Hazard Level 3"];

        // Ambil JSON tanpa cache browser
        function ambilJson(url) {
            return fetch(url + '?v=' + Date.now(), { cache: 'no-store' })
                .then(function (r) {
                    if (!r.ok) throw new Error('HTTP ' + r.status + ' untuk ' + url);
                    return r.json();
                });
        }

        // Muat sepasang data (peta wajib, daftar wilayah boleh gagal)
        function muatSumber(mode) {
            var s = SUMBER[mode];
            return Promise.all([
                ambilJson(s.risk),
                ambilJson(s.hazard).catch(function (err) {
                    console.error('Daftar wilayah tidak termuat:', err);
                    return null;
                })
            ]);
        }

        // Pasang layer baru dulu, baru buang layer lama (supaya tidak ada kedip kosong)
        function pasangLayerRisiko(data) {
            var layerBaru = L.geoJSON(data, {
                pane: 'riskPane',

                style: function (feature) {
                    var warna = getColor(feature.properties.status);
                    return {
                        fillColor: warna,
                        color: warna,
                        weight: 0.5,
                        opacity: 0.4,
                        fillOpacity: getFillOpacity(feature.properties.status)
                    };
                },

                onEachFeature: function (feature, layer) {
                    var status = feature.properties.status;
                    var rain = (feature.properties.rain ?? 0).toFixed(2);

                    layer.bindPopup(
                        "<b>Risk Level:</b> " + STATUS_LABEL_EN[status] + "<br>" +
                        "<b>Rainfall:</b> " + rain + " mm"
                    );
                }
            }).addTo(map);

            if (riskLayer) map.removeLayer(riskLayer);
            riskLayer = layerBaru;
        }

        // Terapkan sepasang data ke tampilan. Posisi & zoom peta TIDAK diubah.
        function terapkanData(mode, risk, hazard) {
            pasangLayerRisiko(risk);
            timeBox.update(risk.metadata, mode);

            hazardData = hazard;
            renderPanel(hazard);

            currentRef = kunciRef(hazard) || kunciRef(risk.metadata);
            modeSekarang = mode;

            // tandai tombol yang aktif
            document.querySelectorAll('.mode-switch button').forEach(function (b) {
                b.classList.toggle('active', b.getAttribute('data-mode') === mode);
            });
        }

        function setSibuk(sibuk) {
            modeSibuk = sibuk;
            document.querySelectorAll('.mode-switch button').forEach(function (b) {
                b.disabled = sibuk;
            });
        }

        // Ganti antara data realtime dan arsip 26 Nov
        function gantiMode(mode) {
            if (modeSibuk || mode === modeSekarang) return;
            setSibuk(true);
            map.closePopup();

            muatSumber(mode)
                .then(function (hasil) {
                    terapkanData(mode, hasil[0], hasil[1]);
                })
                .catch(function (err) {
                    console.error('Gagal memuat data ' + mode + ':', err);
                    alert('Data ' + (mode === 'arsip' ? 'arsip 26 November 2025' : 'realtime') +
                          ' tidak bisa dimuat.');
                })
                .then(function () { setSibuk(false); });
        }

        /* =========================
           AUTO-REFRESH
           Cek ringan: ambil hazard_regions.json (kecil), bandingkan penandanya.
           Kalau beda, baru muat ulang peta (GeoJSON besar).
        ========================= */
        function cekPembaruan() {
            terakhirCek = Date.now();

            // Mode arsip: datanya tetap, tidak perlu dicek. Sedang memuat: lewati.
            if (modeSekarang !== 'realtime' || modeSibuk) return;

            ambilJson(SUMBER.realtime.hazard)
                .then(function (d) {
                    var kunciServer = kunciRef(d);
                    if (!kunciServer || kunciServer === currentRef) return;   // belum berganti

                    console.log('Data baru terdeteksi:', kunciServer, '(tampil:', currentRef + ')');
                    setSibuk(true);
                    return muatSumber('realtime')
                        .then(function (hasil) {
                            // pengguna bisa saja pindah ke arsip selagi memuat
                            if (modeSekarang === 'realtime') {
                                terapkanData('realtime', hasil[0], hasil[1]);
                            }
                        })
                        .then(function () { setSibuk(false); }, function (err) {
                            setSibuk(false);
                            throw err;
                        });
                })
                .catch(function (err) {
                    // gagal cek (internet putus dll): biarkan tampilan lama, coba lagi nanti
                    console.error('Cek pembaruan gagal:', err);
                });
        }

        setInterval(cekPembaruan, INTERVAL_CEK_MS);

        // Tab yang tersembunyi bisa membuat timer tertunda. Begitu tab dibuka lagi,
        // cek langsung kalau sudah lewat dari interval.
        document.addEventListener('visibilitychange', function () {
            if (!document.hidden && (Date.now() - terakhirCek) >= INTERVAL_CEK_MS) {
                cekPembaruan();
            }
        });

        /* =========================
           3. BATAS PROVINSI
        ========================= */
        fetch('/data/sumatra_provinces.geojson?v=' + Date.now())
            .then(response => response.json())
            .then(provinceData => {

                L.geoJSON(provinceData, {
                    pane: 'boundaryPane',
                    interactive: false,
                    style: {
                        color: '#374151',
                        weight: 1.2,
                        fillOpacity: 0,
                        opacity: 0.8
                    }
                }).addTo(map);

            })
            .catch(error => {
                console.error("Error loading province GeoJSON:", error);
            });

        /* =========================
           4. JALAN: Esri Transportation
        ========================= */
        L.tileLayer(
            'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}', {
                pane: 'roadPane',
                maxZoom: 16,
                attribution: 'Roads &copy; Esri',
                crossOrigin: true
            }
        ).addTo(map);

        /* =========================
           5. LABEL KOTA: CARTO Voyager label saja
        ========================= */
        L.tileLayer(
            'https://{s}.basemaps.cartocdn.com/rastertiles/voyager_only_labels/{z}/{x}/{y}.png' + KEY_PARAM, {
                subdomains: 'abcd',
                maxZoom: 20,
                pane: 'labelPane',
                crossOrigin: true
            }
        ).addTo(map);

        /* =========================
           6. LEGEND
        ========================= */
        var legend = L.control({ position: 'bottomright' });

        legend.onAdd = function () {
            var div = L.DomUtil.create('div', 'legend');

            div.innerHTML += '<i style="background:#1EDB6B"></i> Safe (&lt;20 mm/day)<br>';
            div.innerHTML += '<i style="background:#FFC400"></i> Warning (20–50 mm/day)<br>';
            div.innerHTML += '<i style="background:#FF3B3B"></i> Hazard Level 1 (50–110 mm/day)<br>';
            div.innerHTML += '<i style="background:#C81E1E"></i> Hazard Level 2 (110–170 mm/day)<br>';
            div.innerHTML += '<i style="background:#8B3A0F"></i> Hazard Level 3 (≥170 mm/day)<br>';

            return div;
        };

        legend.addTo(map);

        /* =========================
           6b. TOMBOL PILIH DATA (kiri bawah): Realtime / 26 Nov 2025
        ========================= */
        var modeSwitch = L.control({ position: 'bottomleft' });

        modeSwitch.onAdd = function () {
            var div = L.DomUtil.create('div', 'mode-switch');
            div.innerHTML =
                '<button type="button" data-mode="realtime" class="active">Realtime</button>' +
                '<button type="button" data-mode="arsip">26 Nov 2025</button>';

            L.DomEvent.disableClickPropagation(div);

            div.addEventListener('click', function (e) {
                var b = e.target.closest('button');
                if (b) gantiMode(b.getAttribute('data-mode'));
            });

            return div;
        };

        modeSwitch.addTo(map);

        /* =========================
           7. POPUP (isi bisa diganti per menu)
        ========================= */
        var pages = {
            info: {
                title: 'INFORMASI',
                body:
                    '<p><b>Aplikasi ini </b> adalah sistem peringatan dini risiko banjir berbasis web ' +
                    'untuk wilayah Sumatra. Peta ini menampilkan tingkat risiko (Aman, Waspada, ' +
                    'hingga Bahaya Level 3) berdasarkan data curah hujan satelit ' +
                    'NASA GPM IMERG Early Run dengan metode ambang batas (<i>threshold</i>) curah hujan.</p>' +
                    '<p>Klik kotak (grid) pada peta untuk melihat status risiko dan ' +
                    'curah hujan di lokasi tersebut.</p>' +
                    '<p class="modal-note">Sistem ini merupakan produk penelitian dan bukan peringatan resmi. ' +
                    'Informasi resmi mengenai cuaca dan kebencanaan dapat diperoleh dari ' +
                    '<a href="https://www.bmkg.go.id" target="_blank" rel="noopener">BMKG</a>.</p>'
            },
            disclaimer: {
                title: 'DISCLAIMER',
                body:
                    '<p>Aplikasi ini adalah produk penelitian dan bukan peringatan resmi. Data satelit ' +
                    'memiliki keterbatasan, misalnya cenderung menghitung lebih rendah hujan ' +
                    'konvektif yang sangat lokal. Untuk keputusan kebencanaan, rujuk informasi ' +
                    'resmi dari <a href="https://www.bmkg.go.id" target="_blank" rel="noopener">BMKG</a> ' +
                    'dan BNPB.</p>'
            }
        };

        var modal = document.getElementById('infoModal');

        function openModal(key) {
            var page = pages[key || 'info'];
            document.getElementById('modalTitle').textContent = page.title;
            document.getElementById('modalBody').innerHTML = page.body;
            modal.classList.add('show');
        }

        function closeModal() { modal.classList.remove('show'); }

        document.getElementById('modalOk').addEventListener('click', closeModal);

        modal.addEventListener('click', function (e) {
            if (e.target === modal) closeModal();
        });

        /* =========================
           8. SIDEBAR
        ========================= */
        var sidebar = document.getElementById('sidebar');
        var sidebarOverlay = document.getElementById('sidebarOverlay');

        function openSidebar() {
            sidebar.classList.add('show');
            sidebarOverlay.classList.add('show');
        }

        function closeSidebar() {
            sidebar.classList.remove('show');
            sidebarOverlay.classList.remove('show');
        }

        document.getElementById('menuBtn').addEventListener('click', openSidebar);
        document.getElementById('sidebarClose').addEventListener('click', closeSidebar);
        sidebarOverlay.addEventListener('click', closeSidebar);

        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                closeModal();
                closeSidebar();
            }
        });

        // Klik menu di sidebar
        document.querySelectorAll('.sidebar-menu a').forEach(function (link) {
            link.addEventListener('click', function (e) {
                e.preventDefault();
                var page = link.getAttribute('data-page');

                closeSidebar();

                if (page === 'beranda') {
                    map.fitBounds(bounds);
                } else {
                    openModal(page);
                }

                // tandai menu aktif
                document.querySelectorAll('.sidebar-menu a').forEach(function (a) {
                    a.classList.remove('active');
                });
                link.classList.add('active');
            });
        });

        /* =========================
           9. TOMBOL "i" DAN HOME DI BAWAH ZOOM
        ========================= */
        function makeButton(symbol, title, onClick) {
            var ctrl = L.control({ position: 'topright' });

            ctrl.onAdd = function () {
                var div = L.DomUtil.create('div', 'leaflet-bar');
                var btn = L.DomUtil.create('a', 'ctrl-btn', div);
                btn.innerHTML = symbol;
                btn.href = '#';
                btn.title = title;

                L.DomEvent.disableClickPropagation(div);
                L.DomEvent.on(btn, 'click', function (e) {
                    L.DomEvent.preventDefault(e);
                    onClick();
                });

                return div;
            };

            ctrl.addTo(map);
        }

        makeButton('i', 'Informasi S-Hydra', function () { openModal('info'); });
        makeButton('&#8962;', 'Kembali ke tampilan awal', function () { map.fitBounds(bounds); });

        /* =========================
           10. MUAT DATA PERTAMA KALI
        ========================= */
        setSibuk(true);
        muatSumber('realtime')
            .then(function (hasil) {
                terapkanData('realtime', hasil[0], hasil[1]);
            })
            .catch(function (error) {
                console.error("Error loading risk data:", error);
            })
            .then(function () { setSibuk(false); });

        // Tampilkan popup informasi saat web dibuka
        openModal('info');
    </script>

</body>

</html>