"""paths.py: the only file that knows where things lie. Every program of Vellhold asks here.
  inbox     every file that is brought in
  app, web  programs and pages. No figures
  data      the figures of the person: one database (vellhold.db, see store.py), settings, imported files
  backups   one checked copy a day
VELLHOLD_ROOT points the programs to another folder of the same form, for a test."""
import os
from types import SimpleNamespace

j = os.path.join
HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the folder these programs belong to


def of(root):
    """all places under one root"""
    app, web, data, back = (j(root, x) for x in ("app", "web", "data", "backups"))
    d = {k: j(data, k.lower()) for k in ("NETWORTH", "INCOME", "BROKER", "LOGOS", "STATE")}
    return SimpleNamespace(
        ROOT=root, APP=app, WEB=web, DATA=data, BACKUPS=back, INBOX=j(root, "inbox"), DAILY=j(back, "daily"), **d,
        CORE=j(d["BROKER"], "core"), BROKER_DATA=j(d["BROKER"], "DATA.json"), DATABASE=j(data, "vellhold.db"),
        CONFIG=j(d["NETWORTH"], "config.json"), WORTH=j(d["NETWORTH"], "networth.json"), PHOTO=j(data, "settings", "photo.jpg"),
        SHARED=j(web, "shared"), CARDS=j(web, "shared", "cards"), RELEASES=j(app, "releases.json"))


globals().update(vars(of(os.environ.get("VELLHOLD_ROOT") or HOME)))
