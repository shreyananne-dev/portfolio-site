"""Turns your portfolio into a plain website in the 'docs' folder, ready for GitHub Pages."""
import html
import os
import re
import shutil

from app import BASE, app, get_settings

OUT = os.path.join(BASE, 'docs')


def build():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(BASE, 'static'), os.path.join(OUT, 'static'))

    page = app.test_client().get('/').get_data(as_text=True)

    # Make every link relative, so the site works at any address
    page = page.replace('"/static/', '"static/')
    page = page.replace('href="/#', 'href="#').replace('href="/"', 'href="#home"')
    # Remove the private admin link
    page = re.sub(r' &middot; <a href="/login">Admin</a>', '', page)

    # A plain website cannot receive form messages, so show an email button instead
    email = get_settings()['email']
    if email:
        safe = html.escape(email)
        box = ('<div class="card reveal"><h3>Email me directly</h3>'
               '<p class="muted">Tell me about your project and I will reply soon.</p>'
               '<a class="btn" href="mailto:' + safe + '">' + safe + '</a></div>')
    else:
        box = ('<div class="card reveal"><h3>Get in touch</h3>'
               '<p class="muted">Use the profile links on this page to contact me.</p></div>')
    page = re.sub(r'<form class="form card reveal".*?</form>', box, page, flags=re.S)

    with open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page)
    open(os.path.join(OUT, '.nojekyll'), 'w').close()
    print('Done. Your website is in the "docs" folder.')


if __name__ == '__main__':
    build()