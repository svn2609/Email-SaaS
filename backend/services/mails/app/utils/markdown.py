from markdownify import markdownify as md
from bs4 import BeautifulSoup


def turndown(html: str) -> str:
    """
    Replacement for TurndownService using markdownify.

    Equivalent to your JS rules:
    - removes <script>, <style>, <img>
    - strips <a> but keeps text
    - converts the rest to markdown
    """
    if not html:
        return ""

    soup = BeautifulSoup(html, "html.parser")

    # Remove scripts and styles
    for tag in soup(["script", "style"]):
        tag.decompose()

    # Remove images
    for img in soup.find_all("img"):
        img.decompose()

    # Remove links but keep their text (like your turndown rule)
    for a in soup.find_all("a"):
        a.replace_with(a.get_text())

    cleaned_html = str(soup)

    # Convert HTML to Markdown
    markdown = md(
        cleaned_html,
        strip=["a", "img"],   # extra safety
    )

    return markdown.strip()


print(turndown("""<div>
  <h1>Hello</h1>
  <p>This is <a href="https://openai.com">OpenAI</a></p>
  <script>alert('hi')</script>
  <img src="evil.png"/>
</div>"""))