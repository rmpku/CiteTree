// Without JavaScript all three examples and their full-size links remain visible.
const links = document.querySelectorAll('.tabs a');
function showExample(active) {
  for (const link of links) {
    document.querySelector(link.hash).hidden = link !== active;
    if (link === active) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  }
}
for (const link of links) {
  link.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    showExample(link);
  });
}
showExample([...links].find(link => link.hash === location.hash) || links[0]);
