from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor

prs = Presentation()

# Slide 1 - Title Slide
slide1 = prs.slides.add_slide(prs.slide_layouts[0])
slide1.shapes.title.text = "Python Project"
slide1.placeholders[1].text = "Presented by: SHANMUGAPRIYAN D\nRoll No: 25AD197"

# Slide 2 - Abstract
slide2 = prs.slides.add_slide(prs.slide_layouts[1])
slide2.shapes.title.text = "Abstract"
content2 = slide2.placeholders[1]
content2.text = "• Brief overview of the Python project\n• Key problem statement addressed\n• Main objectives and methodology\n• Summary of results and outcomes\n• Impact and applications"

# Slide 3 - Introduction and Objectives
slide3 = prs.slides.add_slide(prs.slide_layouts[1])
slide3.shapes.title.text = "Introduction and Objectives"
content3 = slide3.placeholders[1]
content3.text = "Introduction:\n• Background and motivation\n• Problem statement\n• Scope of the project\n\nObjectives:\n• Primary goal of the project\n• Specific aims to achieve\n• Expected deliverables"

# Slide 4 - Tools and Technologies, System Architecture
slide4 = prs.slides.add_slide(prs.slide_layouts[1])
slide4.shapes.title.text = "Tools and Technologies / System Architecture"
content4 = slide4.placeholders[1]
content4.text = "Tools and Technologies:\n• Python 3.x\n• [Add libraries/frameworks used]\n• Development environment\n• Database/Storage solutions\n\nSystem Architecture:\n• High-level system design\n• Key components and modules\n• Data flow diagram"

# Slide 5 - Advantages
slide5 = prs.slides.add_slide(prs.slide_layouts[1])
slide5.shapes.title.text = "Advantages"
content5 = slide5.placeholders[1]
content5.text = "• Improved efficiency and performance\n• Scalable and maintainable solution\n• Cost-effective implementation\n• User-friendly interface\n• Easy integration with existing systems\n• Robust error handling and reliability"

# Slide 6 - Conclusion
slide6 = prs.slides.add_slide(prs.slide_layouts[1])
slide6.shapes.title.text = "Conclusion"
content6 = slide6.placeholders[1]
content6.text = "• Summary of key achievements\n• Project outcomes and results\n• Challenges faced and solutions\n• Future scope and enhancements\n• Lessons learned during development"

# Slide 7 - Thank You
slide7 = prs.slides.add_slide(prs.slide_layouts[2])
slide7.shapes.title.text = "Thank You"
slide7.placeholders[1].text = "Questions?"

prs.save("Python_Project_Presentation.pptx")
print("Presentation created successfully: Python_Project_Presentation.pptx")
