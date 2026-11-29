[app]

title = Speelakker Kassa
package.name = speelakkerkassa
package.domain = speelakker.nl

source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,svg,json,txt,csv
source.exclude_dirs = .git,.venv,venv,__pycache__,build,dist,bin,tests,docs,.idea,.vscode,backups,KassaSync,data/backups,data/exports,data/reports

version = 0.5.0

orientation = landscape
fullscreen = 1

icon.filename = data/logo.png
presplash.filename = data/logo.png

android.api = 33
android.minapi = 24
android.ndk = 25b

android.archs = arm64-v8a, armeabi-v7a

# Laat permissies eerst leeg tenzij later echt nodig
android.permissions =

# Logcat makkelijk leesbaar houden tijdens debuggen
log_level = 2

# Python-for-android bootstrap
p4a.bootstrap = sdl2

# Vaste python-for-android-release (Python 3.11, past bij NDK 25b).
# De nieuwste versie bouwt met Python 3.14 en faalt dan op de pip-installatie.
p4a.branch = v2024.01.21

# Geen byte-compile issues uit oude caches
warn_on_root = 1

android.enable_androidx = True
android.accept_sdk_license = True
#android.extra_manifest_application_arguments = android_res/fileprovider_application.xml
#android.add_resources = android_res/xml:xml
requirements = python3,kivy,pillow,pyjnius

[buildozer]

log_level = 2
warn_on_root = 1