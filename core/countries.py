"""ISO 3166-1 alpha-2 country choices shared by Website and Desktop."""
import pycountry


def country_choices():
    return sorted(((item.alpha_2,item.name) for item in pycountry.countries),key=lambda row:row[1])


def valid_country_code(value):
    return isinstance(value,str) and len(value)==2 and pycountry.countries.get(alpha_2=value) is not None
