import logging
from reportlab.pdfgen import canvas

logger = logging.getLogger(__name__)

STANDARD_REPORTLAB_FONTS = {
    'helvetica': 'Helvetica',
    'helvetica-bold': 'Helvetica-Bold',
    'helvetica-oblique': 'Helvetica-Oblique',
    'helvetica-boldoblique': 'Helvetica-BoldOblique',
    'times-roman': 'Times-Roman',
    'times-bold': 'Times-Bold',
    'times-italic': 'Times-Italic',
    'times-bolditalic': 'Times-BoldItalic',
    'courier': 'Courier',
    'courier-bold': 'Courier-Bold',
    'courier-oblique': 'Courier-Oblique',
    'courier-boldoblique': 'Courier-BoldOblique',
    'symbol': 'Symbol',
    'zapfdingbats': 'ZapfDingbats'
}

def get_best_font_match(font_name, is_bold=False, is_italic=False):
    """
    Given a font name extracted from a PDF (e.g. 'ArialMT', 'TimesNewRomanPS-BoldItalicMT', 'Calibri'),
    matches it to an available ReportLab standard font or standard fallback font.
    
    Returns:
        (matched_font_name, substituted_flag, substitution_note)
    """
    if not font_name:
        return 'Helvetica', True, "Original font metadata missing. Fallback to Helvetica."
    
    clean_name = font_name.lower().replace(' ', '').replace('-', '').replace('+', '')
    
    # Check for direct standard font matches
    for key, std_name in STANDARD_REPORTLAB_FONTS.items():
        if key in clean_name:
            return std_name, False, f"Matched standard PDF font '{std_name}'."

    # Analyze style modifiers from font name or boolean parameters
    bold = is_bold or 'bold' in clean_name or 'heavy' in clean_name or 'black' in clean_name
    italic = is_italic or 'italic' in clean_name or 'oblique' in clean_name or 'slanted' in clean_name
    
    # Categorize font family
    if any(serif_kw in clean_name for serif_kw in ['times', 'georgia', 'serif', 'garamond', 'cambria', 'baskerville', 'minion']):
        if bold and italic:
            matched = 'Times-BoldItalic'
        elif bold:
            matched = 'Times-Bold'
        elif italic:
            matched = 'Times-Italic'
        else:
            matched = 'Times-Roman'
        note = f"Font '{font_name}' substituted with standard Serif font '{matched}'."
        return matched, True, note

    elif any(mono_kw in clean_name for mono_kw in ['courier', 'consolas', 'mono', 'code', 'menlo', 'monaco']):
        if bold and italic:
            matched = 'Courier-BoldOblique'
        elif bold:
            matched = 'Courier-Bold'
        elif italic:
            matched = 'Courier-Oblique'
        else:
            matched = 'Courier'
        note = f"Font '{font_name}' substituted with standard Monospace font '{matched}'."
        return matched, True, note

    else:
        # Default to Sans-Serif (Helvetica)
        if bold and italic:
            matched = 'Helvetica-BoldOblique'
        elif bold:
            matched = 'Helvetica-Bold'
        elif italic:
            matched = 'Helvetica-Oblique'
        else:
            matched = 'Helvetica'
        
        note = f"Font '{font_name}' substituted with standard Sans-Serif font '{matched}'."
        return matched, True, note
