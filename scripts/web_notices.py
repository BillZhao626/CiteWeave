"""Preserve installed frontend dependency license texts in the generated web distribution."""

import hashlib
import json

from citeweave.settings import ROOT

# These two published npm archives omit their monorepo's license file. Preserve
# the license from each release's registry gitHead, without network at build time.
SUPPLEMENTAL_LICENSES = {
    "remark-math@6.0.0": "d5d0660b150810a535bbb07eac6cc96a4510aa24",
    "rehype-katex@7.0.1": "88a9497e1ede93b958237c85edbf5651faeca7af",
}
SUPPLEMENTAL_SHA256 = "87fe7ffe657580b2df32d527dcd4aeb7c5739204d5ca623f3b2e2ad3cd8279d5"


def prepare():
    store = ROOT / "apps/web/node_modules/.pnpm"
    manifests = list(store.glob("*/node_modules/*/package.json")) + list(
        store.glob("*/node_modules/@*/*/package.json")
    )
    packages, texts = {}, {}
    for path in manifests:
        package = json.loads(path.read_text(encoding="utf-8"))
        if not package.get("name") or not package.get("version"):
            continue
        identity = package["name"] + "@" + package["version"]
        references = []
        for file in sorted(path.parent.iterdir()):
            if file.is_file() and any(word in file.name.upper() for word in ("LICENSE", "COPYING", "NOTICE")):
                raw = file.read_bytes()
                key = hashlib.sha256(raw).hexdigest()
                texts[key] = raw.decode("utf-8", errors="replace")
                references.append(key)
        license_source = None
        if not references and identity in SUPPLEMENTAL_LICENSES:
            if package.get("license") != "MIT":
                raise ValueError("supplemental_frontend_license_identity")
            raw = (ROOT / "scripts/licenses/remark-math-MIT.txt").read_bytes()
            # Git checkouts may normalize text line endings on Windows.
            raw = raw.replace(b"\r\n", b"\n")
            key = hashlib.sha256(raw).hexdigest()
            if key != SUPPLEMENTAL_SHA256:
                raise ValueError("supplemental_frontend_license_hash")
            texts[key] = raw.decode("utf-8")
            references.append(key)
            license_source = (
                "https://github.com/remarkjs/remark-math/blob/" + SUPPLEMENTAL_LICENSES[identity] + "/license"
            )
        packages[identity] = dict(
            license=package.get("license") or package.get("licenses"),
            source=package.get("repository") or package.get("homepage"),
            texts=references,
        )
        if license_source is not None:
            packages[identity]["license_source"] = license_source
    lines = [
        "CiteWeave frontend third-party notices",
        "",
        "Includes installed build tools as well as runtime dependencies. Third-party terms remain unchanged.",
        "No node_modules or third-party binaries are included in the source candidate. Built assets preserve available installed notices below.",
        "",
    ]
    for identity, info in sorted(packages.items()):
        lines.extend([identity, json.dumps(info, ensure_ascii=False), ""])
    for key, value in sorted(texts.items()):
        lines.extend(["LICENSE TEXT SHA-256 " + key, value, ""])
    target = ROOT / "apps/web/public/THIRD_PARTY_NOTICES.txt"
    target.write_text("\n".join(lines), encoding="utf-8")
    print(f"Prepared frontend notices for {len(packages)} installed packages")


if __name__ == "__main__":
    prepare()
