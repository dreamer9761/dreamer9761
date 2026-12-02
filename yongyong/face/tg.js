// 텔레그램 미니앱으로 열렸을 때: 텔레그램이 서명한 정보(initData)를 서버에 같이 보내 '누가 열었는지' 확인받는다 (용용이 로그인 대신).
window.TG = (() => {
  const app = window.Telegram && window.Telegram.WebApp;
  let init = (app && app.initData) || "";
  try {  // 다른 페이지로 넘어가도 유지 (주소의 #tgWebAppData 는 첫 페이지에만 있음)
    if (init) sessionStorage.setItem("tgInit", init); else init = sessionStorage.getItem("tgInit") || "";
  } catch (e) {}
  const on = !!init;
  if (app && on) {
    app.ready(); app.expand();
    const p = (app.initDataUnsafe && app.initDataUnsafe.start_param) || "";
    if (p === "map" && !location.pathname.endsWith("assoc.html") && !sessionStorage.getItem("tgRouted")) {
      try { sessionStorage.setItem("tgRouted", "1"); } catch (e) {}
      location.replace("assoc.html");
    }
  }
  document.addEventListener("DOMContentLoaded", () => {
    if (on) document.querySelectorAll('nav a[href="/"]').forEach((a) => a.remove());
  });
  return {
    on,
    headers: () => (on ? { "X-Tg-Init": init } : {}),
    message: (code) => code === 403 ? "용용이에 등록한 사람이나 스마트로보코리아 단체방 구성원만 볼 수 있어요."
      : "텔레그램에서 다시 열어 주세요 (24시간이 지나면 다시 열어야 해요).",
  };
})();
