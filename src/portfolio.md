---
home: true
portfolio: true
title: 作者简介
welcome: 👋 你好，我是
name: 周贤中
# avatar: https://theme-hope-assets.vuejs.press/hero/conan.png
avatar: /assets/image/bauhaus-pianist.png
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

<img :src="$withBase('/clock-fish.svg')" width="112" height="112" alt="闭着眼睛的时钟鱼，身上画着方波，尾巴连着接地符号">

我是个业余码农，这条鱼倒是个全职的。它叫**时钟鱼（Clock Fish）**，专职摸鱼。

最早的标志是一张极简电路图，我把时钟输入端 `CLK` 接到了地。对一个上升沿触发的寄存器来说，上班的规矩很简单，时钟信号每从低电平跳到高电平一次，它就记下一份新数据。可接地以后，信号就一直停在低电平。

所以它一次班也没上过，考勤却是全勤。毕竟，每一个上升沿它都在。

后来我把这个笑话画成了一条鱼。身上的方波是它梦里的时钟，尾巴下面的接地符号才是它的实际接线。背鳍上的一点红，沿用了老标志里「摸鱼」两个字的颜色。至于眼睛为什么闭着，换你等这么久，你也困。

首页引用了歌德的「一切始于行动」。我和它分工明确，**我负责行动，它负责等下一个上升沿。**

<style>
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
