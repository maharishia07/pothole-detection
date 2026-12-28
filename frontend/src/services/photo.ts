const SIDE = 1600; // the server keeps no more than this

/** Phone photos can be larger than the server accepts. A file the browser cannot read goes as it is: the server says why. */
export async function shrink(file: File): Promise<Blob> {
  try {
    const picture = await createImageBitmap(file); // turned upright
    const scale = Math.min(1, SIDE / Math.max(picture.width, picture.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(picture.width * scale);
    canvas.height = Math.round(picture.height * scale);
    canvas.getContext('2d')!.drawImage(picture, 0, 0, canvas.width, canvas.height);
    picture.close();
    return await new Promise((done) => canvas.toBlob((small) => done(small ?? file), 'image/jpeg', 0.9));
  } catch {
    return file;
  }
}
