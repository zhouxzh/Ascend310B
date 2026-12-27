---
home: true
portfolio: true
title: 作者简介
welcome: 👋 你好，我是
name: 周贤中
avatar: /assets/image/clock-fish-grand-piano.webp
avatarAlt: 戴圆眼镜的灰猫老师坐在琴凳上弹奏三角钢琴，小老鼠在敞开的琴盖下踩着琴弦跳舞，鲸鲨时钟鱼在舷窗里打盹。
description: 一个业余的码农
social: true
email: zhouxzh@gdut.edu.cn
timeline: false
article: false
star: false
# 文章信息
articleInfo: false
# 页面配置
pageInfo: false
# 博客信息

titles:
  - 博士


footer: false
---

## 我的搭档，时钟鱼

<figure class="clock-fish-portrait">
  <img :src="$withBase('/clock-fish-whale-768.webp')" width="384" height="384" alt="一条闭眼微笑的小鲸鲨，蓝背上布满白色星点，肚子上有方波，尾巴下挂着接地符号">
  <figcaption>生于珠海，游于算力之海。</figcaption>
</figure>

我是个业余码农，这条鱼倒是个全职的。它叫**时钟鱼（Clock Fish）**，专职摸鱼。

我来自广东珠海。给时钟鱼挑原型时，我想到了珠海长隆的鲸鲨。宽宽的脑袋，蓝背上撒着一片白色星点，慢悠悠地游过来，像是连赶时间这件事都没听说过。就它了。

它为什么叫时钟鱼？这得从我的学生画的第一版标志说起。那是一张电路图，图中寄存器的时钟输入端 `CLK` 接了地。这个寄存器只在时钟信号从低电平跳到高电平的那一刻记下新数据。可这一接地，时钟就停在了低电平。

所以它一次班也没上过，考勤却是全勤。毕竟，每一个上升沿它都在。

你看它肚子上的方波，那是它梦里的时钟。再看尾巴下面的接地符号，那才是实际接线。背鳍上的一点珊瑚红，沿用了老标志里「摸鱼」两个字的颜色。至于眼睛为什么闭着，换你等这么久，你也困。

维特在 5 月 22 日的信里写道：「我回到自己的内心，发现了一个世界！」我问时钟鱼，闭着眼睛看见了什么。它说，**「一整片海。还有一个快要来的上升沿。」**

<style>
.clock-fish-portrait {
  float: right;
  width: min(43%, 24rem);
  margin: .35rem 0 1.5rem 2rem;
  text-align: center;
}
.clock-fish-portrait img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 1.3rem;
}
.clock-fish-portrait figcaption { margin-top: .65rem; color: var(--book-accent); }
@media (max-width: 719px) {
  .clock-fish-portrait { float: none; width: min(100%, 21rem); margin: 1.2rem auto; }
}
#portfolio {
  display: grid;
  grid-template-columns: minmax(0, 38rem) minmax(0, 28rem);
  justify-content: center;
  align-items: center;
  gap: clamp(1.5rem, 5vw, 5rem);
  padding: clamp(1.5rem, 6vw, 6rem) 5%;
}
#portfolio .vp-portfolio-avatar,
#portfolio .vp-portfolio-container,
#portfolio .vp-portfolio-info {
  position: static;
  width: 100%;
  height: auto;
  min-height: 0;
  max-width: none;
  flex-basis: 100%;
  padding: 0;
  background: transparent;
}
#portfolio .vp-portfolio-avatar img {
  width: 100%;
  height: auto;
  max-height: none;
  border-radius: 12px;
}
@media (max-width: 959px) {
  #portfolio { grid-template-columns: minmax(0, 32rem); }
}
</style>
