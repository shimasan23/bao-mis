from django import template
register = template.Library()

@register.filter
def get_requirements_by_user(requirements, user):
    return requirements.filter(uploader=user).first() if requirements else None
