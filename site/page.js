const options = document.querySelectorAll('.choices button');
const shot = document.querySelector('.shot img');
for (const option of options) {
  option.onclick = () => {
    for (const item of options) item.setAttribute('aria-pressed', item === option);
    shot.src = 'images/' + option.dataset.image + '.png';
    shot.alt = option.dataset.alt;
  };
}
const preview = document.querySelector('dialog');
for (const button of document.querySelectorAll('.shot, .gallery button')) {
  button.onclick = () => {
    const image = button.querySelector('img').cloneNode();
    image.loading = 'eager';
    preview.querySelector('img').replaceWith(image);
    preview.showModal();
  };
}
preview.onclick = () => preview.close();
