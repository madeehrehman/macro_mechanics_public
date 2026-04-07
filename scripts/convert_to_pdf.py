"""Convert markdown to PDF with professional report formatting."""
import sys
import re
from pathlib import Path
from datetime import datetime

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, KeepTogether
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
    from reportlab.platypus.tableofcontents import TableOfContents
except ImportError:
    print("Installing required packages...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "reportlab", "-q"])
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, KeepTogether
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

class NumberedCanvas:
    """Custom canvas for page numbers and headers."""
    def __init__(self, canvas, doc):
        self.canvas = canvas
        self.doc = doc
        self.page_num = 0
        
    def draw_page_number(self):
        """Draw page number at bottom center."""
        self.page_num += 1
        self.canvas.saveState()
        self.canvas.setFont("Helvetica", 9)
        self.canvas.setFillColor(colors.HexColor('#666666'))
        page_text = f"Page {self.page_num}"
        page_width = self.canvas.stringWidth(page_text, "Helvetica", 9)
        self.canvas.drawRightString(letter[0] - 0.75*inch, 0.5*inch, page_text)
        self.canvas.restoreState()

def parse_markdown_table(line):
    """Parse markdown table line."""
    if '|' not in line:
        return None
    cells = [cell.strip() for cell in line.split('|')]
    if cells and not cells[0]:
        cells = cells[1:]
    if cells and not cells[-1]:
        cells = cells[:-1]
    return cells

def markdown_to_pdf(md_file: str, pdf_file: str):
    """Convert markdown file to professional PDF report."""
    # Read markdown file
    with open(md_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # Track sections for TOC
    sections = []
    current_section_num = 0
    current_subsection_num = 0
    
    # Create PDF with professional margins and page numbering
    class NumberedDocTemplate(SimpleDocTemplate):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            
        def afterPage(self):
            """Add page number after each page."""
            self.canv.saveState()
            self.canv.setFont("Helvetica", 9)
            self.canv.setFillColor(colors.HexColor('#666666'))
            page_text = f"Page {self.page}"
            self.canv.drawRightString(letter[0] - 0.75*inch, 0.5*inch, page_text)
            self.canv.restoreState()
    
    doc = NumberedDocTemplate(pdf_file, pagesize=letter,
                          rightMargin=0.75*inch, leftMargin=0.75*inch,
                          topMargin=1*inch, bottomMargin=0.75*inch)
    
    # Container for elements
    elements = []
    
    # Define professional styles
    styles = getSampleStyleSheet()
    
    # Title page style
    title_style = ParagraphStyle(
        'Title',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#1a1a1a'),
        spaceAfter=20,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold',
    )
    
    subtitle_style = ParagraphStyle(
        'Subtitle',
        parent=styles['Normal'],
        fontSize=14,
        textColor=colors.HexColor('#555555'),
        spaceAfter=30,
        alignment=TA_CENTER,
        fontName='Helvetica',
    )
    
    # Section styles
    section_style = ParagraphStyle(
        'Section',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#1a1a1a'),
        spaceBefore=20,
        spaceAfter=12,
        fontName='Helvetica-Bold',
        borderWidth=0,
        borderPadding=0,
    )
    
    subsection_style = ParagraphStyle(
        'Subsection',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#2a2a2a'),
        spaceBefore=16,
        spaceAfter=10,
        fontName='Helvetica-Bold',
    )
    
    subsubsection_style = ParagraphStyle(
        'Subsubsection',
        parent=styles['Heading3'],
        fontSize=12,
        textColor=colors.HexColor('#3a3a3a'),
        spaceBefore=12,
        spaceAfter=8,
        fontName='Helvetica-Bold',
    )
    
    normal_style = ParagraphStyle(
        'Normal',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#333333'),
    )
    
    toc_style = ParagraphStyle(
        'TOC',
        parent=styles['Normal'],
        fontSize=11,
        leading=16,
        leftIndent=0,
        spaceAfter=8,
    )
    
    toc_title_style = ParagraphStyle(
        'TOCTitle',
        parent=styles['Heading1'],
        fontSize=20,
        textColor=colors.HexColor('#1a1a1a'),
        spaceAfter=20,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold',
    )
    
    # TITLE PAGE
    elements.append(Spacer(1, 2*inch))
    elements.append(Paragraph("Executive Summary", title_style))
    elements.append(Spacer(1, 0.3*inch))
    elements.append(Paragraph("Datasets, Series, Sources & Frequencies", subtitle_style))
    elements.append(Spacer(1, 0.5*inch))
    elements.append(Paragraph("Macro Mechanics Platform", subtitle_style))
    elements.append(Spacer(1, 1.5*inch))
    elements.append(Paragraph(f"Generated: {datetime.now().strftime('%B %d, %Y')}", 
                             ParagraphStyle('Date', parent=normal_style, alignment=TA_CENTER, fontSize=10)))
    elements.append(PageBreak())
    
    # TABLE OF CONTENTS PAGE
    elements.append(Spacer(1, 0.5*inch))
    elements.append(Paragraph("Table of Contents", toc_title_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Parse document to build TOC
    toc_entries = []
    section_counter = 0
    subsection_counter = 0
    
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        if line_stripped.startswith('## ') and not line_stripped.startswith('###'):
            section_counter += 1
            subsection_counter = 0
            section_title = line_stripped[3:].strip()
            # Remove markdown formatting
            section_title = re.sub(r'\*\*(.*?)\*\*', r'\1', section_title)
            toc_entries.append((section_counter, section_title, 'section'))
        elif line_stripped.startswith('### '):
            subsection_counter += 1
            subsection_title = line_stripped[4:].strip()
            subsection_title = re.sub(r'\*\*(.*?)\*\*', r'\1', subsection_title)
            toc_entries.append((f"{section_counter}.{subsection_counter}", subsection_title, 'subsection'))
    
    # Add TOC entries
    for entry_num, entry_title, entry_type in toc_entries:
        if entry_type == 'section':
            toc_text = f"<b>{entry_num}. {entry_title}</b>"
            elements.append(Paragraph(toc_text, toc_style))
        else:
            toc_text = f"&nbsp;&nbsp;&nbsp;&nbsp;{entry_num} {entry_title}"
            elements.append(Paragraph(toc_text, ParagraphStyle('TOCSub', parent=toc_style, fontSize=10, leftIndent=20)))
    
    elements.append(PageBreak())
    
    # Parse markdown content
    i = 0
    in_table = False
    table_data = []
    table_headers = None
    section_counter = 0
    subsection_counter = 0
    
    while i < len(lines):
        line = lines[i].rstrip()
        
        # Skip empty lines (but add spacing)
        if not line:
            if not in_table:
                elements.append(Spacer(1, 0.15*inch))
            i += 1
            continue
        
        # Check for table
        if '|' in line and not line.startswith('---'):
            cells = parse_markdown_table(line)
            if cells:
                if not in_table:
                    in_table = True
                    table_data = []
                if i + 1 < len(lines) and '---' in lines[i + 1]:
                    table_headers = cells
                    i += 2
                    continue
                else:
                    table_data.append(cells)
            i += 1
            continue
        
        # Process table if we were in one
        if in_table and (not line or '|' not in line or line.startswith('---')):
            if table_data:
                all_data = []
                if table_headers:
                    all_data.append(table_headers)
                all_data.extend(table_data)
                
                available_width = letter[0] - (0.75*inch * 2)
                num_cols = len(all_data[0]) if all_data else 0
                
                # Smart column width calculation
                col_widths = None
                if num_cols > 0:
                    # Find longest column (usually description)
                    desc_col_idx = None
                    max_length = 0
                    for col_idx in range(num_cols):
                        col_length = max(len(str(row[col_idx])) for row in all_data if col_idx < len(row))
                        if col_length > max_length:
                            max_length = col_length
                            desc_col_idx = col_idx
                    
                    if desc_col_idx is not None and num_cols > 3:
                        base_width = available_width / num_cols
                        col_widths = [base_width * 0.6] * num_cols
                        # Give description and dashboard columns more space
                        for idx in [desc_col_idx]:
                            if idx < len(col_widths):
                                col_widths[idx] = base_width * 1.8
                        # Adjust to fit
                        total = sum(col_widths)
                        col_widths = [w * (available_width / total) for w in col_widths]
                    else:
                        col_widths = [available_width / num_cols] * num_cols
                
                # Wrap text in cells
                wrapped_data = []
                for row in all_data:
                    wrapped_row = []
                    for cell_idx, cell in enumerate(row):
                        cell_text = str(cell) if cell else ""
                        if col_widths and cell_idx < len(col_widths):
                            chars_per_line = int((col_widths[cell_idx] / 72) * 12)
                            if len(cell_text) > chars_per_line * 1.5:
                                wrapped_row.append(Paragraph(cell_text, ParagraphStyle(
                                    'TableCell',
                                    fontName='Helvetica',
                                    fontSize=7,
                                    leading=8,
                                    wordWrap='CJK'
                                )))
                            else:
                                wrapped_row.append(cell_text)
                        else:
                            wrapped_row.append(cell_text)
                    wrapped_data.append(wrapped_row)
                
                # Create table
                table = Table(wrapped_data, repeatRows=1 if table_headers else 0, colWidths=col_widths)
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 8),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                    ('TOPPADDING', (0, 0), (-1, 0), 8),
                    ('LEFTPADDING', (0, 0), (-1, -1), 6),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                    ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#333333')),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (-1, -1), 7),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
                    ('WORDWRAP', (0, 0), (-1, -1), True),
                ]))
                elements.append(KeepTogether(table))
                elements.append(Spacer(1, 0.3*inch))
            in_table = False
            table_data = []
            table_headers = None
        
        # Headers with page breaks for major sections
        if line.startswith('# '):
            text = line[2:].strip()
            text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
            elements.append(PageBreak())
            elements.append(Paragraph(text, section_style))
            elements.append(Spacer(1, 0.2*inch))
        elif line.startswith('## '):
            section_counter += 1
            subsection_counter = 0
            text = line[3:].strip()
            text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
            elements.append(PageBreak())
            elements.append(Paragraph(f"{section_counter}. {text}", section_style))
            elements.append(Spacer(1, 0.2*inch))
        elif line.startswith('### '):
            subsection_counter += 1
            text = line[4:].strip()
            text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
            elements.append(Paragraph(f"{section_counter}.{subsection_counter} {text}", subsection_style))
            elements.append(Spacer(1, 0.15*inch))
        elif line.startswith('#### '):
            text = line[5:].strip()
            text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
            elements.append(Paragraph(text, subsubsection_style))
            elements.append(Spacer(1, 0.1*inch))
        # Horizontal rule
        elif line.startswith('---'):
            elements.append(Spacer(1, 0.3*inch))
        # Bullet list
        elif line.startswith('- ') or line.startswith('* '):
            text = line[2:].strip()
            text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
            text = re.sub(r'`(.*?)`', r'<font name="Courier" size="9">\1</font>', text)
            elements.append(Paragraph(f"• {text}", normal_style))
        # Regular paragraph
        else:
            text = line
            text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
            text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
            text = re.sub(r'`(.*?)`', r'<font name="Courier" size="9">\1</font>', text)
            if text.strip():
                elements.append(Paragraph(text, normal_style))
        
        i += 1
    
    # Process any remaining table
    if in_table and table_data:
        all_data = []
        if table_headers:
            all_data.append(table_headers)
        all_data.extend(table_data)
        
        available_width = letter[0] - (0.75*inch * 2)
        num_cols = len(all_data[0]) if all_data else 0
        col_widths = [available_width / num_cols] * num_cols if num_cols > 0 else None
        
        wrapped_data = []
        for row in all_data:
            wrapped_row = []
            for cell_idx, cell in enumerate(row):
                cell_text = str(cell) if cell else ""
                if col_widths and cell_idx < len(col_widths) and len(cell_text) > 50:
                    wrapped_row.append(Paragraph(cell_text, ParagraphStyle(
                        'TableCell',
                        fontName='Helvetica',
                        fontSize=7,
                        leading=8,
                        wordWrap='CJK'
                    )))
                else:
                    wrapped_row.append(cell_text)
            wrapped_data.append(wrapped_row)
        
        table = Table(wrapped_data, repeatRows=1 if table_headers else 0, colWidths=col_widths)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#333333')),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 7),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
            ('WORDWRAP', (0, 0), (-1, -1), True),
        ]))
        elements.append(KeepTogether(table))
    
    # Build PDF
    doc.build(elements)
    print(f"Professional PDF report generated successfully: {pdf_file}")

if __name__ == "__main__":
    md_file = "DATASET_EXECUTIVE_SUMMARY.md"
    pdf_file = "DATASET_EXECUTIVE_SUMMARY.pdf"
    
    if not Path(md_file).exists():
        print(f"Error: {md_file} not found")
        sys.exit(1)
    
    try:
        markdown_to_pdf(md_file, pdf_file)
    except Exception as e:
        print(f"Error converting to PDF: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
