"""Extracts Siril's exact UI structure from the Glade .ui files.

Outputs (into android/app/src/main/assets/ui/):
  menus.json    - header-bar popover menus and their nested legacy menus
  dialogs.json  - inventory of every dialog .ui with its title and widget count

The menu tree mirrors src/gui/uifiles/siril.ui: GtkModelButton entries reference
GtkMenu objects through menu-name, and those GtkMenus contain the real items.
"""
import json
import os
import re
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "siril", "src", "gui", "uifiles")
OUT = os.path.join(ROOT, "android", "app", "src", "main", "assets", "ui")


def props(e):
    return {p.get("name"): (p.text or "").strip() for p in e.findall("property")}


def child_objects(e, tag="child"):
    for c in e.findall(tag):
        o = c.find("object")
        if o is not None:
            yield o


def text_of(o):
    p = props(o)
    return p.get("text") or p.get("label") or ""


def menu_from_gtkmenu(o, depth=0):
    """Serialize a legacy GtkMenu (class GtkMenu) into a list of items."""
    items = []
    if depth > 8:
        return items
    for c in o.findall("child"):
        sub = c.find("object")
        if sub is None:
            continue
        cls = sub.get("class")
        p = props(sub)
        label = re.sub(r"_(?=[A-Za-z])", "", p.get("label", ""))  # strip mnemonic
        label = label.replace("&amp;", "&")
        entry = None
        if cls == "GtkSeparatorMenuItem":
            items.append({"type": "separator"})
            continue
        if cls in ("GtkMenuItem", "GtkCheckMenuItem", "GtkRadioMenuItem", "GtkImageMenuItem"):
            entry = {"type": "item", "label": label, "id": sub.get("id", "")}
            if cls == "GtkCheckMenuItem":
                entry["check"] = True
                entry["active"] = p.get("active") == "True"
            if cls == "GtkRadioMenuItem":
                entry["radio"] = True
            handler = None
            for sig in sub.findall("signal"):
                if sig.get("name") in ("activate", "toggled", "button-release-event"):
                    handler = sig.get("handler")
                    break
            if handler:
                entry["handler"] = handler
            # submenu may be a direct child object or nested under child[type=submenu]
            submenu = sub.find("child[@type='submenu']/object")
            if submenu is None:
                for ch in sub.findall("child"):
                    if ch.get("type") == "submenu":
                        submenu = ch.find("object")
                        break
            if submenu is None:
                submenu = sub.find("child/object")
            if submenu is not None and submenu.get("class") == "GtkMenu":
                entry["children"] = menu_from_gtkmenu(submenu, depth + 1)
        if entry:
            items.append(entry)
    # trailing separators are noise
    while items and items[-1]["type"] == "separator":
        items.pop()
    return items


def menu_from_modelbutton(o, all_objects, depth=0):
    """Serialize a GtkPopoverMenu body: GtkModelButton rows, each optionally
    referencing a legacy GtkMenu via menu-name."""
    items = []
    if depth > 8:
        return items
    p = props(o)
    label = p.get("text") or p.get("label") or ""
    entry = {"type": "item", "label": label, "id": o.get("id", "")}
    if p.get("action-name"):
        entry["action"] = p["action-name"]
    if p.get("menu-name"):
        target = all_objects.get(p["menu-name"])
        if target is not None:
            entry["children"] = menu_from_gtkmenu(target)
    handler = None
    for sig in o.findall("signal"):
        if sig.get("name") in ("clicked", "activate", "button-release-event", "toggled"):
            handler = sig.get("handler")
            break
    if handler:
        entry["handler"] = handler
    items.append(entry)
    return items


def walk_menu_container(o, all_objects, depth=0):
    """Walk a popover page: GtkModelButton rows and separators in order."""
    items = []
    if depth > 8:
        return items
    for c in o.findall("child"):
        sub = c.find("object")
        if sub is None:
            continue
        cls = sub.get("class")
        if cls == "GtkModelButton":
            p = props(sub)
            entry = {"type": "item", "label": p.get("text") or p.get("label") or "",
                     "id": sub.get("id", "")}
            if p.get("action-name"):
                entry["action"] = p["action-name"]
            if p.get("menu-name"):
                entry["page"] = p["menu-name"]
            handler = None
            for sig in sub.findall("signal"):
                if sig.get("name") in ("clicked", "activate", "button-release-event", "toggled"):
                    handler = sig.get("handler")
                    break
            if handler:
                entry["handler"] = handler
            items.append(entry)
        elif cls == "GtkSeparator":
            items.append({"type": "separator"})
        elif cls in ("GtkBox", "GtkGrid", "GtkScrolledWindow"):
            items.extend(walk_menu_container(sub, all_objects, depth + 1))
        elif cls == "GtkLabel":
            p = props(sub)
            txt = p.get("label") or p.get("text") or ""
            if txt:
                items.append({"type": "header", "label": txt})
    while items and items[-1]["type"] == "separator":
        items.pop()
    return items


def pages_of_popover(o, all_objects):
    """A GtkPopoverMenu is a stack of pages; packing submenu names each page."""
    pages = {}
    order = []
    for c in o.findall("child"):
        sub = c.find("object")
        if sub is None:
            continue
        pk = c.find("packing")
        name = "main"
        if pk is not None:
            pp = props(pk)
            name = pp.get("submenu") or pp.get("name") or "main"
        pages[name] = walk_menu_container(sub, all_objects)
        order.append(name)
    if "main" not in pages and order:
        pages["main"] = pages[order[0]]
        order.insert(0, "main")
    return {"pages": pages, "order": order}


def main():
    os.makedirs(OUT, exist_ok=True)
    tree = ET.parse(os.path.join(SRC, "siril.ui"))
    root = tree.getroot()

    all_objects = {}
    model_buttons = {}
    for o in root.iter("object"):
        oid = o.get("id")
        if not oid:
            continue
        all_objects[oid] = o
        if o.get("class") == "GtkModelButton":
            model_buttons[oid] = o

    # Menu buttons in the header bar point at popovers through popup/popover properties.
    header = None
    for o in root.iter("object"):
        if o.get("id") == "headerbar":
            header = o
            break

    menus = {}
    if header is not None:
        for mb in header.iter("object"):
            if mb.get("class") != "GtkMenuButton":
                continue
            p = props(mb)
            target_id = p.get("popover") or p.get("menu-model") or p.get("popup")
            if not target_id:
                c = mb.find("child/object")
                if c is not None:
                    target_id = c.get("id")
            if target_id and target_id in all_objects:
                target = all_objects[target_id]
                page_data = pages_of_popover(target, all_objects)
                menus[mb.get("id")] = {
                    "label": p.get("tooltip-text") or mb.get("id"),
                    "id": target_id,
                    **page_data,
                }

    # Fallback: export the four known popovers even if header parsing changes.
    for mid, name in (("main_menu", "hamburger-menu"),
                      ("processing_menu", "header_processing_button"),
                      ("tools_menu", "header_tools_button"),
                      ("proofing_menu", "header_precision_button")):
        if name in menus:
            continue
        o = all_objects.get(mid)
        if o is not None:
            menus[name] = {
                "label": name,
                "id": mid,
                **pages_of_popover(o, all_objects),
            }

    with open(os.path.join(OUT, "menus.json"), "w", encoding="utf-8") as f:
        json.dump(menus, f, indent=2, ensure_ascii=False)

    dialogs = []
    for fn in sorted(os.listdir(SRC)):
        if not fn.endswith(".ui") or fn == "siril.ui":
            continue
        path = os.path.join(SRC, fn)
        try:
            t = ET.parse(path)
        except ET.ParseError:
            continue
        r = t.getroot()
        title = ""
        wid = ""
        for o in r.iter("object"):
            cls = o.get("class") or ""
            if cls.endswith("Window") or cls.endswith("Dialog"):
                p = props(o)
                title = p.get("title", "")
                wid = o.get("id", "")
                if title:
                    break
        widgets = sum(1 for _ in r.iter("object"))
        dialogs.append({"file": fn, "id": wid, "title": title, "widgets": widgets})

    with open(os.path.join(OUT, "dialogs.json"), "w", encoding="utf-8") as f:
        json.dump(dialogs, f, indent=2, ensure_ascii=False)

    print("menus:", len(menus), "dialogs:", len(dialogs))
    for k, v in menus.items():
        print(" ", k, "pages:", len(v["pages"]), "order:", v["order"])


if __name__ == "__main__":
    main()
