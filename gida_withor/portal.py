"""Bayi portalı: sipariş/teklif/fatura/irsaliye sayfalarında ekler ve karşılıklı mesajlaşma."""

from __future__ import annotations

import frappe
import frappe.permissions
from frappe import _
from frappe.utils import cstr, strip_html

PORTAL_DOCTYPES = ("Quotation", "Sales Order", "Sales Invoice", "Delivery Note")
MAX_MESAJ = 2000


def _belge(doctype: str, name: str):
	"""Belgeyi döndürür; kullanıcı panelden ya da portaldan okuyamıyorsa PermissionError."""
	if doctype not in PORTAL_DOCTYPES or not name:
		raise frappe.PermissionError
	doc = frappe.get_doc(doctype, name)
	# Önce portal yetkisi; panel izni sessiz kontrol edilir (bayiye "izin yok" penceresi basılmasın)
	if not (
		frappe.has_website_permission(doc)
		or frappe.permissions.has_permission(doctype, "read", doc, print_logs=False)
	):
		raise frappe.PermissionError
	return doc


def _portal_kullanicisi() -> bool:
	return frappe.get_cached_value("User", frappe.session.user, "user_type") == "Website User"


# ---- Ekler -------------------------------------------------------------------------------

def update_website_context(context):
	"""hooks.update_website_context: portal belge sayfasına ek listesini koyar.

	ERPNext v16'nın order.html şablonu `attachments` bekliyor ama get_context bunu doldurmuyor.
	"""
	doc = context.get("doc")
	if not doc or getattr(doc, "doctype", None) not in PORTAL_DOCTYPES or context.get("attachments"):
		return
	if frappe.session.user == "Guest":
		return
	try:
		_belge(doc.doctype, doc.name)
	except frappe.PermissionError:
		return
	files = frappe.get_all(
		"File",
		fields=["name", "file_name", "file_url", "is_private"],
		filters={"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "is_folder": 0},
		order_by="creation asc",
	)
	for f in files:
		if f.is_private:
			# Gizli dosya: yetki kontrolü yapan uç üzerinden açılır
			f.file_url = "/api/method/gida_withor.portal.ek_indir?file=" + frappe.utils.quote(f.name)
	return {"attachments": files}


@frappe.whitelist()
def ek_indir(file: str):
	f = frappe.get_doc("File", file)
	if not f.attached_to_doctype or not f.attached_to_name:
		raise frappe.PermissionError
	_belge(f.attached_to_doctype, f.attached_to_name)
	frappe.local.response.filename = f.file_name
	frappe.local.response.filecontent = f.get_content()
	frappe.local.response.type = "download"
	frappe.local.response.display_content_as = "inline"


# ---- Mesajlar ----------------------------------------------------------------------------

@frappe.whitelist()
def mesajlar(doctype: str, name: str):
	_belge(doctype, name)
	return frappe.get_all(
		"Portal Mesaji",
		filters={"reference_doctype": doctype, "reference_name": name},
		fields=["name", "sender_type", "sender_name", "message", "creation"],
		order_by="creation asc",
	)


@frappe.whitelist(methods=["POST"])
def mesaj_gonder(doctype: str, name: str, message: str):
	doc = _belge(doctype, name)
	message = cstr(strip_html(message or "")).strip()
	if not message:
		frappe.throw(_("Mesaj boş olamaz"))
	if len(message) > MAX_MESAJ:
		frappe.throw(_("Mesaj en fazla {0} karakter olabilir").format(MAX_MESAJ))

	bayi = _portal_kullanicisi()
	m = frappe.get_doc(
		{
			"doctype": "Portal Mesaji",
			"reference_doctype": doctype,
			"reference_name": name,
			"customer": doc.get("customer") or (doc.get("party_name") if doc.get("quotation_to") == "Customer" else None),
			"sender_type": "Bayi" if bayi else "Firma",
			"sender": frappe.session.user,
			"sender_name": frappe.utils.get_fullname(frappe.session.user),
			"message": message,
		}
	)
	m.insert(ignore_permissions=True)

	if bayi:
		_firmaya_bildir(doc, m)
	else:
		_bayiye_eposta(doc, m)
	return {"name": m.name}


def _firmaya_bildir(doc, m):
	"""Bayi yazınca panel kullanıcılarına zil bildirimi."""
	users = frappe.get_all(
		"Has Role",
		filters={"role": ["in", ["Sales Manager", "System Manager"]], "parenttype": "User"},
		pluck="parent",
		distinct=True,
	)
	users = [
		u for u in users
		if u not in ("Administrator", "Guest")
		and frappe.db.get_value("User", u, ["enabled", "user_type"], as_dict=True) == {"enabled": 1, "user_type": "System User"}
	]
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if users:
		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"document_type": doc.doctype,
				"document_name": doc.name,
				"from_user": m.sender,
				"subject": _("{0} {1} için bayi mesajı: {2}").format(_(doc.doctype), doc.name, m.message[:80]),
				"email_content": frappe.utils.escape_html(m.message),
			},
		)


def _bayiye_eposta(doc, m):
	"""Firma yanıtlayınca, belgeye portal erişimi olan iletişim e-postasına haber ver (e-posta hesabı varsa)."""
	to = doc.get("contact_email")
	if not to:
		return
	path = {"Quotation": "quotations", "Sales Order": "orders", "Sales Invoice": "invoices", "Delivery Note": "shipments"}[doc.doctype]
	try:
		frappe.sendmail(
			recipients=[to],
			subject=_("{0} için yeni mesaj").format(doc.name),
			message=(
				f"<p>{frappe.utils.escape_html(m.message)}</p>"
				f'<p><a href="{frappe.utils.get_url()}/{path}/{doc.name}">{_("Belgeyi aç ve yanıtla")}</a></p>'
			),
			reference_doctype=doc.doctype,
			reference_name=doc.name,
		)
	except Exception:
		# E-posta ayarlı değilse mesaj yine kaydedilir; hatayı loglayıp devam et
		frappe.log_error(title="Portal mesajı e-postası gönderilemedi")
