"""ISO 3166-1 alpha-2 country choices shared by Website and Desktop."""
import pycountry
import gettext
from functools import lru_cache


@lru_cache(maxsize=3)
def country_choices(locale="en"):
    translator=gettext.translation("iso3166-1",pycountry.LOCALES_DIR,languages=[locale],fallback=True)
    return sorted(((item.alpha_2,translator.gettext(item.name)) for item in pycountry.countries),key=lambda row:row[1])


def valid_country_code(value):
    return isinstance(value,str) and len(value)==2 and pycountry.countries.get(alpha_2=value) is not None
