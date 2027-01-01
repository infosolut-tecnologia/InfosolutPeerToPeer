// Gera os ícones do InfosolutPeerToPeer a partir do mesmo desenho de icone.svg (só biblioteca padrão).
// Uso, na raiz do repositório: go run res/infosolut/gerar_icones.go
package main

import (
	"bytes"
	"encoding/binary"
	"image"
	"image/color"
	"image/png"
	"os"
)

type retangulo struct{ x, y, w, h, r float64 }

var (
	marinho = color.NRGBA{0x12, 0x2c, 0x43, 0xff}
	azul    = color.NRGBA{0x29, 0x57, 0xa4, 0xff}
	formas  = []struct {
		r retangulo
		c color.NRGBA
	}{
		{retangulo{16, 32, 224, 160, 16}, marinho},
		{retangulo{32, 48, 192, 128, 6}, azul},
		{retangulo{112, 192, 32, 24, 0}, marinho},
		{retangulo{72, 216, 112, 16, 8}, marinho},
	}
)

func (q retangulo) contem(x, y float64) bool {
	if x < q.x || y < q.y || x > q.x+q.w || y > q.y+q.h {
		return false
	}
	cx := min(max(x, q.x+q.r), q.x+q.w-q.r)
	cy := min(max(y, q.y+q.r), q.y+q.h-q.r)
	return (x-cx)*(x-cx)+(y-cy)*(y-cy) <= q.r*q.r
}

func desenhar(n int) *image.NRGBA { return desenharEm(n, 1, false) }

// desenharEm usa 4x4 amostras por pixel (bordas suaves). escala encolhe o desenho em volta do centro; aviso faz o
// ícone da barra do Android: só o contorno em branco, com a tela vazada.
func desenharEm(n int, escala float64, aviso bool) *image.NRGBA {
	img := image.NewNRGBA(image.Rect(0, 0, n, n))
	const s = 4
	for py := 0; py < n; py++ {
		for px := 0; px < n; px++ {
			var r, g, b, a float64
			for sy := 0; sy < s; sy++ {
				for sx := 0; sx < s; sx++ {
					x := (float64(px) + (float64(sx)+0.5)/s) * 256 / float64(n)
					x = (x-128)/escala + 128
					y := (float64(py) + (float64(sy)+0.5)/s) * 256 / float64(n)
					y = (y-128)/escala + 128
					for i := len(formas) - 1; i >= 0; i-- {
						if formas[i].r.contem(x, y) {
							c := formas[i].c
							if aviso {
								if c == azul {
									break
								}
								c = color.NRGBA{0xff, 0xff, 0xff, 0xff}
							}
							r, g, b, a = r+float64(c.R), g+float64(c.G), b+float64(c.B), a+1
							break
						}
					}
				}
			}
			if a > 0 {
				img.SetNRGBA(px, py, color.NRGBA{uint8(r / a), uint8(g / a), uint8(b / a), uint8(255 * a / (s * s))})
			}
		}
	}
	return img
}

func pngDe(n int) []byte { return emPNG(desenhar(n)) }

func emPNG(img image.Image) []byte {
	var buf bytes.Buffer
	if err := png.Encode(&buf, img); err != nil {
		panic(err)
	}
	return buf.Bytes()
}

// dib: entrada BMP 32 bits (de baixo para cima + máscara AND), lida por qualquer compilador de recursos.
func dib(n int) []byte {
	img := desenhar(n)
	var buf bytes.Buffer
	binary.Write(&buf, binary.LittleEndian, []uint32{40, uint32(n), uint32(2 * n)})
	binary.Write(&buf, binary.LittleEndian, []uint16{1, 32})
	binary.Write(&buf, binary.LittleEndian, []uint32{0, 0, 0, 0, 0, 0})
	for y := n - 1; y >= 0; y-- {
		for x := 0; x < n; x++ {
			c := img.NRGBAAt(x, y)
			buf.Write([]byte{c.B, c.G, c.R, c.A})
		}
	}
	buf.Write(make([]byte, ((n+31)/32)*4*n)) // máscara AND zerada: a transparência vem do alfa
	return buf.Bytes()
}

func ico(tamanhos ...int) []byte {
	var dados [][]byte
	for _, n := range tamanhos {
		if n >= 256 {
			dados = append(dados, pngDe(n))
		} else {
			dados = append(dados, dib(n))
		}
	}
	var buf bytes.Buffer
	binary.Write(&buf, binary.LittleEndian, []uint16{0, 1, uint16(len(tamanhos))})
	pos := 6 + 16*len(tamanhos)
	for i, n := range tamanhos {
		lado := byte(n % 256) // 0 = 256
		buf.Write([]byte{lado, lado, 0, 0})
		binary.Write(&buf, binary.LittleEndian, []uint16{1, 32})
		binary.Write(&buf, binary.LittleEndian, []uint32{uint32(len(dados[i])), uint32(pos)})
		pos += len(dados[i])
	}
	for _, d := range dados {
		buf.Write(d)
	}
	return buf.Bytes()
}

func gravar(caminho string, b []byte) {
	if err := os.WriteFile(caminho, b, 0o644); err != nil {
		panic(err)
	}
}

func main() {
	todos := ico(16, 24, 32, 48, 64, 128, 256)
	gravar("res/icon.ico", todos)
	gravar("flutter/windows/runner/resources/app_icon.ico", todos)
	gravar("res/tray-icon.ico", ico(16, 24, 32, 48))
	gravar("res/icon.png", pngDe(1024))
	gravar("res/mac-icon.png", pngDe(1024))
	gravar("res/32x32.png", pngDe(32))
	gravar("res/64x64.png", pngDe(64))
	gravar("res/128x128.png", pngDe(128))
	gravar("res/128x128@2x.png", pngDe(256))
	svg, err := os.ReadFile("res/infosolut/icone.svg")
	if err != nil {
		panic(err)
	}
	gravar("flutter/assets/icon.svg", svg)
	gravar("res/scalable.svg", svg)
	for pasta, x := range map[string]float64{"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4} {
		dir := "flutter/android/app/src/main/res/mipmap-" + pasta + "/"
		gravar(dir+"ic_launcher.png", pngDe(int(48*x)))
		gravar(dir+"ic_launcher_round.png", pngDe(int(48*x)))
		// O Android recorta a borda: o desenho fica nos 66 dp centrais dos 108.
		gravar(dir+"ic_launcher_foreground.png", emPNG(desenharEm(int(108*x), 0.56, false)))
		gravar(dir+"ic_stat_logo.png", emPNG(desenharEm(int(24*x), 1, true)))
	}
}
