"""Small shared course-credit presentation, independent from the lesson/media contract.

Input is the public, validated central attribution record (or None for an
unregistered course). Do not infer creators or model identities in this layer.
"""
from html import escape


ROLE_LABELS = {
    "modeling_revision": "建模修订",
    "teaching_presentation": "教学呈现",
    "engineering": "工程维护",
    "verification": "验证",
    "source_registration": "首次入库（Git 署名）",
    "source_revision": "课程源修订（Git 署名）",
}


def _label(person):
    name = person.get("name") or "未登记"
    model = person.get("model")
    return f"{name} · 模型：{model}" if model else f"{name} · 模型未登记"


def attribution_summary_text(record=None):
    """Compact authorship only. Revisions never substitute for a creator."""
    creators = (record or {}).get("creators") or []
    labels = [_label(person) for person in creators] or ["未登记 · 模型未登记"]
    return "创建：" + "；".join(labels)


def render_attribution_summary(record=None, css_class="small course-attribution"):
    return f'<p class="{escape(css_class, quote=True)}">{escape(attribution_summary_text(record))}</p>'


def _person_detail(person, role):
    source = person.get("source")
    note = person.get("note")
    commit = person.get("commit")
    details = f' <span>依据：{escape(source)}</span>' if source else ""
    if commit:
        details += f' <span>提交：<code>{escape(commit)}</code></span>'
    if note:
        details += f' <span>说明：{escape(note)}</span>'
    return f'<li><strong>{escape(role)}：</strong>{escape(_label(person))}{details}</li>'


def render_attribution_details(record=None, css_class="small attribution-details"):
    """Show roles/model/source and context only on the expanded details surface.

    Source is plain, escaped evidence text, not executable markup or a guessed
    external URL. Original creators and later contributors are separate groups.
    """
    record = record or {}
    creators = record.get("creators") or []
    contributors = record.get("contributors") or []
    evidence = record.get("evidence") or []
    creator_rows = ("".join(_person_detail(person, "创建") for person in creators)
                    or "<li>创建者未登记；模型未登记。</li>")
    contributor_rows = ("".join(_person_detail(person, ROLE_LABELS.get(person.get("role"), "角色未登记"))
                                for person in contributors)
                        or "<li>暂无已登记贡献者。</li>")
    evidence_html = (f'<p><strong>署名依据与边界</strong></p><ul>'
                     + "".join(f"<li>{escape(item)}</li>" for item in evidence) + "</ul>"
                     if evidence else "")
    return (f'<details class="{escape(css_class, quote=True)}">'
            '<summary>署名与贡献记录</summary>'
            f'<p><strong>创建者</strong></p><ul>{creator_rows}</ul>'
            f'<p><strong>后续贡献者</strong>（不替代创建者）</p><ul>{contributor_rows}</ul>'
            f'{evidence_html}</details>')
