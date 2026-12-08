#!/usr/bin/env python3
"""Apply custom branding before building.

Environment variables:
  RS_SERVER   ID/relay server (host or IP). Required.
  RS_KEY      Public key of the server (id_ed25519.pub). Required.
  RS_API      API server for login and address book. Optional, defaults to http://<RS_SERVER>:21114.
  APP_NAME    Application name. Optional, defaults to "RustDesk".
  COMPANY     Company name shown in the exe properties. Optional.
  WEBSITE_URL "Website" link in the About page. Optional, https only.
  PRIVACY_URL "Privacy Statement" link in the About page. Optional, https only.
  ANDROID_PACKAGE  Android applicationId (e.g. pe.perusoftware.remote). Only for Android builds.
  ANDROID_LABEL    Name under the launcher icon, spaces allowed. Optional, defaults to APP_NAME.

Files:
  branding/logo.png       Square logo (ideally 1024x1024, transparent). Optional.
  branding/logo_wide.png       Wide logo for the main window header (max 300x60). Optional.
  branding/logo_wide_dark.png  Same logo for the dark theme. Optional.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def path(*parts):
    return os.path.join(ROOT, *parts)


def sub_file(rel, pattern, repl, count=1):
    p = path(rel)
    with open(p, encoding="utf-8") as f:
        text = f.read()
    new, n = re.subn(pattern, repl, text, count=count)
    if n == 0:
        sys.exit(f"Pattern not found in {rel}: {pattern}")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(new)


def rust_str(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def apply_config(server, key, api, app_name):
    cfg = "libs/hbb_common/src/config.rs"
    sub_file(cfg, r'pub const RENDEZVOUS_SERVERS: &\[&str\] = &\[[^\]]*\];',
             lambda _: f'pub const RENDEZVOUS_SERVERS: &[&str] = &["{rust_str(server)}"];')
    sub_file(cfg, r'pub const RS_PUB_KEY: &str = "[^"]*";',
             lambda _: f'pub const RS_PUB_KEY: &str = "{rust_str(key)}";')
    sub_file(cfg, r'APP_NAME: RwLock<String> = RwLock::new\("RustDesk"\.to_owned\(\)\)',
             lambda _: f'APP_NAME: RwLock<String> = RwLock::new("{rust_str(app_name)}".to_owned())')
    # Desktop defaults to 1:1 ("original"), which crops large remote screens; fit them instead.
    sub_file(cfg, r'keys::OPTION_VIEW_STYLE => self\.get_string\(key, "original", vec!\["adaptive"\]\)',
             lambda _: 'keys::OPTION_VIEW_STYLE => self.get_string(key, "adaptive", vec!["original"])')
    # The server is built in, so the "custom-rendezvous-server" option stays empty and the
    # app would otherwise think it uses the public RustDesk server ("setup your own server" tip).
    sub_file("src/common.rs",
             r'pub fn using_public_server\(\) -> bool \{\n[^}]*\}',
             lambda _: 'pub fn using_public_server() -> bool {\n    false\n}')
    # Without an "api-server" option the client falls back to the public admin.rustdesk.com.
    sub_file("src/common.rs", r'"https://admin\.rustdesk\.com"\.to_owned\(\)\n\}',
             lambda _: f'"{rust_str(api)}".to_owned()\n}}')


def apply_app_name_texts(app_name):
    # Texts shown in the UI that do not go through translate().
    sub_file("flutter/lib/desktop/widgets/tabbar_widget.dart",
             r'child: const Text\(\n(\s*)"RustDesk",',
             lambda m: f'child: const Text(\n{m.group(1)}"{app_name}",')
    sub_file("src/auth_2fa.rs", r'const ISSUER: &str = "RustDesk";',
             lambda _: f'const ISSUER: &str = "{rust_str(app_name)}";')


def dart_str(s):
    return s.replace("\\", "\\\\").replace("'", "\\'").replace("$", "\\$")


def apply_about_links(website_url, privacy_url, company):
    page = "flutter/lib/desktop/pages/desktop_setting_page.dart"
    if company:
        sub_file(page, r"\} Purslane Tech Pte\. Ltd\.\\n",
                 lambda _: f"}} {dart_str(company)}\\n")
    if privacy_url:
        sub_file(page, r"launchUrlString\('https://rustdesk\.com/privacy\.html'\)",
                 lambda _: f"launchUrlString('{privacy_url}')")
    if website_url:
        sub_file(page, r"launchUrlString\('https://rustdesk\.com'\)",
                 lambda _: f"launchUrlString('{website_url}')")


def apply_exe_info(app_name, company):
    rc = "flutter/windows/runner/Runner.rc"
    sub_file(rc, r'VALUE "ProductName", "[^"]*"', lambda _: f'VALUE "ProductName", "{app_name}"')
    sub_file(rc, r'VALUE "FileDescription", "[^"]*"', lambda _: f'VALUE "FileDescription", "{app_name}"')
    if company:
        sub_file(rc, r'VALUE "CompanyName", "[^"]*"', lambda _: f'VALUE "CompanyName", "{company}"')
        sub_file(rc, r'VALUE "LegalCopyright", "[^"]*"', lambda _: f'VALUE "LegalCopyright", "{company}"')
    for toml in ("Cargo.toml", "libs/portable/Cargo.toml"):
        sub_file(toml, r'\nProductName = "[^"]*"', lambda _: f'\nProductName = "{app_name}"')
        sub_file(toml, r'\nFileDescription = "[^"]*"', lambda _: f'\nFileDescription = "{app_name}"')
        if company:
            sub_file(toml, r'\nLegalCopyright = "[^"]*"',
                     lambda _: f'\nLegalCopyright = "{company}"\nCompanyName = "{company}"')


def apply_android(app_name, package_id):
    # app_name here is the Android label: the launcher only shows it, so spaces are fine.
    # Only the applicationId changes; the Kotlin classes keep the com.carriez.flutter_hbb
    # namespace, so the JNI bindings and component names stay valid.
    sub_file("flutter/android/app/build.gradle", r'applicationId "com\.carriez\.flutter_hbb"',
             lambda _: f'applicationId "{package_id}"')
    manifest = "flutter/android/app/src/main/AndroidManifest.xml"
    sub_file(manifest, r'android:label="RustDesk"', lambda _: f'android:label="{app_name}"')
    sub_file(manifest, r'android:label="RustDesk Input"', lambda _: f'android:label="{app_name} Input"')
    sub_file("flutter/android/app/src/main/res/values/strings.xml", "RustDesk", lambda _: app_name, count=0)
    service = "flutter/android/app/src/main/kotlin/com/carriez/flutter_hbb/MainService.kt"
    sub_file(service, r'const val DEFAULT_NOTIFY_TITLE = "RustDesk"',
             lambda _: f'const val DEFAULT_NOTIFY_TITLE = "{app_name}"')
    sub_file(service, r'val channelName = "RustDesk Service"', lambda _: f'val channelName = "{app_name} Service"')
    sub_file(service, r'description = "RustDesk Service Channel"',
             lambda _: f'description = "{app_name} Service Channel"')

    logo = path("branding", "logo.png")
    if not os.path.exists(logo):
        return
    from PIL import Image, ImageDraw

    img = Image.open(logo).convert("RGBA")
    side = max(img.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    res = "flutter/android/app/src/main/res"
    for density, size in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        legacy = Image.new("RGBA", (size, size), (255, 255, 255, 255))
        inner = round(size * 0.84)
        legacy.alpha_composite(square.resize((inner, inner), Image.LANCZOS),
                               ((size - inner) // 2, (size - inner) // 2))
        legacy.save(path(res, f"mipmap-{density}", "ic_launcher.png"))
        legacy.save(path(res, f"mipmap-{density}", "ic_launcher_round.png"))
        # Adaptive icon foreground: 108dp canvas, the logo kept inside the 66dp safe zone.
        fg_size = size * 108 // 48
        inner = fg_size * 60 // 108
        fg = Image.new("RGBA", (fg_size, fg_size), (0, 0, 0, 0))
        fg.alpha_composite(square.resize((inner, inner), Image.LANCZOS),
                           ((fg_size - inner) // 2, (fg_size - inner) // 2))
        fg.save(path(res, f"mipmap-{density}", "ic_launcher_foreground.png"))
    # Floating window shown at the screen edge while sharing: white circle with the logo,
    # same layout as the original vector. nodpi keeps it sharp; the view scales it down.
    size = 640
    bubble = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(bubble).ellipse((0, 0, size - 1, size - 1), fill=(255, 255, 255, 255))
    inner = size * 62 // 100
    bubble.alpha_composite(square.resize((inner, inner), Image.LANCZOS),
                           ((size - inner) // 2, (size - inner) // 2))
    os.remove(path(res, "drawable", "floating_window.xml"))
    os.makedirs(path(res, "drawable-nodpi"), exist_ok=True)
    bubble.save(path(res, "drawable-nodpi", "floating_window.png"))
    print("Android icons replaced")


def apply_icons():
    logo = path("branding", "logo.png")
    if not os.path.exists(logo):
        print("branding/logo.png not found, keeping default icons")
        return
    from PIL import Image

    img = Image.open(logo).convert("RGBA")
    side = max(img.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))

    def png(rel, size):
        square.resize((size, size), Image.LANCZOS).save(path(rel))

    def ico(rel):
        square.save(path(rel), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    png("res/icon.png", 1024)
    png("res/mac-icon.png", 1024)
    png("res/32x32.png", 32)
    png("res/64x64.png", 64)
    png("res/128x128.png", 128)
    png("res/128x128@2x.png", 256)
    png("flutter/assets/icon.png", 256)
    ico("res/icon.ico")
    ico("res/tray-icon.ico")
    ico("flutter/windows/runner/resources/app_icon.ico")
    print("Icons replaced")

    def header_logo(src, *targets):
        if not os.path.exists(path("branding", src)):
            return
        w = Image.open(path("branding", src)).convert("RGBA")
        w.thumbnail((600, 120), Image.LANCZOS)
        for t in targets:
            w.save(path("flutter/assets", t))
        print(f"Header logo added: {', '.join(targets)}")

    header_logo("logo_wide.png", "logo.png", "logo_light.png")
    header_logo("logo_wide_dark.png", "logo_dark.png")


def main():
    server = os.environ.get("RS_SERVER", "").strip()
    key = os.environ.get("RS_KEY", "").strip()
    api_host = re.sub(r":\d+$", "", server)
    api = os.environ.get("RS_API", "").strip() or f"http://{api_host}:21114"
    app_name = os.environ.get("APP_NAME", "").strip() or "RustDesk"
    company = os.environ.get("COMPANY", "").strip()
    website_url = os.environ.get("WEBSITE_URL", "").strip()
    privacy_url = os.environ.get("PRIVACY_URL", "").strip()
    android_package = os.environ.get("ANDROID_PACKAGE", "").strip()
    android_label = os.environ.get("ANDROID_LABEL", "").strip() or app_name
    if not re.fullmatch(r"[A-Za-z0-9 _.-]+", android_label):
        sys.exit(f"Invalid ANDROID_LABEL '{android_label}': use letters, numbers, spaces, '.', '-' and '_'")
    if android_package and not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", android_package):
        sys.exit(f"Invalid ANDROID_PACKAGE '{android_package}'")
    if not server or not key:
        sys.exit("RS_SERVER and RS_KEY are required")
    if not re.fullmatch(r"https?://[A-Za-z0-9.:\[\]_-]+", api):
        sys.exit(f"Invalid RS_API '{api}': use http(s)://host[:port]")
    for url in (website_url, privacy_url):
        if url and not re.fullmatch(r"https://[A-Za-z0-9._~:/?#@!$&()*+,;=%-]+", url):
            sys.exit(f"Invalid URL '{url}': must start with https:// and contain no quotes or spaces")
    # Same rule the installer enforces (validate_install_app_name in src/platform/mod.rs).
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_-]*", app_name):
        sys.exit(f"Invalid APP_NAME '{app_name}': use only letters, numbers, hyphens and underscores")
    apply_config(server, key, api, app_name)
    apply_exe_info(app_name, company)
    apply_app_name_texts(app_name)
    apply_about_links(website_url, privacy_url, company)
    apply_icons()
    if android_package:
        apply_android(android_label, android_package)
    print(f"Branding applied: app name '{app_name}'")


if __name__ == "__main__":
    main()
