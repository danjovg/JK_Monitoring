from django import template

register = template.Library()


@register.filter
def gtq(value):
    try:
        return f"Q{float(value):,.2f}"
    except (ValueError, TypeError):
        return "Q0.00"
