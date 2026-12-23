In this last stage, you'll deal with bad light. After this, your reader can handle most of what a real camera sends it.

### One threshold isn't enough

When one side of the photo is in the shade, white paper in the dark part can be darker than black ink in the bright part. No single threshold works for the entire image:

```
bright side:   paper 235   ink 100
dark side:     paper  65   ink  28
```

What still holds is that ink is darker than the paper **around it**. So give every part of the image its own threshold (**adaptive thresholding**). For example:

- Divide the image into tiles, and find the darkest and brightest pixel in and around each of them. The threshold is halfway between them.
- Or compare every pixel with the average of the pixels around it. A **summed-area table** makes that fast: each entry holds the sum of all pixels above and to the left of it, so you can get the sum of any rectangle from the entries at its 4 corners.

The area you look at must be larger than the dark center of a finder pattern (3x3 modules). Otherwise the center is compared with only itself, and it disappears. But if the area is too large, the light changes too much within it, and you're back to the original problem.

### Noise

Pixels have random errors, too. Averaging every pixel with its 8 neighbors removes most of them. Be careful with areas that contain only paper: the darkest and brightest pixel there are both noise. When there's little contrast in an area, treat all of it as light.

### Tests

The tester will run the `decode` command on symbols of versions 1 to 6 at any angle. One side of every symbol is in the shade: across the symbol, in a random direction, the light drops to 25% to 32% of what it is on the bright side. Some images also have noise, a slight blur and some perspective:

```bash
$ ./your_program.sh decode photo.pgm
camera, matrix, garden
```

### Notes

- Try both thresholds, the one for the entire image and the adaptive one, and use whichever gives a result that decodes without problems.
- It isn't enough that the finder, timing and alignment patterns look right. There's no pattern in the bottom right corner, so if only that corner is in the shade, everything looks fine until you decode it.
- Images can still have a few wrong modules. The tester only uses the levels `M`, `Q` and `H` here, so error correction can fix them.
- Congratulations! Try it on a photo of your own: `magick photo.jpg -colorspace gray -resize 800x800 -depth 8 photo.pgm`.
