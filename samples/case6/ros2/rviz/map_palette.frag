#version 420 compatibility
#define BINDING(n) layout(binding = n)

// Match the texture units in Humble's indexed_8bit_image.material at link time.
varying vec2 UV;
BINDING(0) uniform sampler2D eight_bit_image;
BINDING(1) uniform sampler1D palette;
uniform float alpha;

void main()
{
    float index = texture2D(eight_bit_image, UV).r;
    vec4 entry = texture1D(palette, (index * 255.0 + 0.5) / 256.0);
    gl_FragColor = vec4(entry.rgb, entry.a * alpha);
}
