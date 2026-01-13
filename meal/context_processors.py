from .models import CockpitConfig

def cockpit_branding(request):
    # Try to get the config, otherwise use defaults
    config = CockpitConfig.objects.first()
    
    if not config:
        return {
            'COCKPIT_LOGO': '',
            'COCKPIT_TITLE': 'TFB Cockpit',
            'COLOR_PRIMARY': '#005B3F',
            'COLOR_SECONDARY': '#D65641',
            'COLOR_SIDEBAR': '#003223',
            'COLOR_SIDEBAR_TEXT': '#FFFFFF',
            'COLOR_BG': '#F3F4F6',
        }
    
    return {
        'COCKPIT_LOGO': config.logo.url if config.logo else '',
        'COCKPIT_TITLE': config.site_title,
        'COLOR_PRIMARY': config.primary_color,
        'COLOR_SECONDARY': config.secondary_color,
        'COLOR_SIDEBAR': config.sidebar_bg_color,
        'COLOR_SIDEBAR_TEXT': config.sidebar_text_color,
        'COLOR_BG': config.bg_color,
    }