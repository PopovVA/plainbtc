/* Sign-in code e-mail (10 languages), sent through Resend with the RESEND_API_KEY secret. */
const T = {
  en: ["Your PlainBTC sign-in code: {code}", "Your sign-in code", "Enter this code on plainbtc.com to open your portfolio. It works for 10 minutes.", "If you did not ask for it, ignore this email: nobody can sign in without the code."],
  es: ["Tu código para entrar en PlainBTC: {code}", "Tu código de acceso", "Escribe este código en plainbtc.com para abrir tu portafolio. Vale durante 10 minutos.", "Si no lo pediste, ignora este correo: nadie puede entrar sin el código."],
  pt: ["Seu código de acesso ao PlainBTC: {code}", "Seu código de acesso", "Digite este código em plainbtc.com para abrir sua carteira. Ele vale por 10 minutos.", "Se você não pediu, ignore este e-mail: ninguém entra sem o código."],
  fr: ["Votre code de connexion PlainBTC : {code}", "Votre code de connexion", "Saisissez ce code sur plainbtc.com pour ouvrir votre portefeuille. Il est valable 10 minutes.", "Si vous ne l'avez pas demandé, ignorez cet e-mail : personne ne peut se connecter sans le code."],
  de: ["Ihr PlainBTC-Anmeldecode: {code}", "Ihr Anmeldecode", "Geben Sie diesen Code auf plainbtc.com ein, um Ihr Portfolio zu öffnen. Er gilt 10 Minuten.", "Wenn Sie ihn nicht angefordert haben, ignorieren Sie diese E-Mail: Ohne den Code kann sich niemand anmelden."],
  ru: ["Код входа в PlainBTC: {code}", "Ваш код для входа", "Введите этот код на plainbtc.com, чтобы открыть свой портфель. Код действует 10 минут.", "Если вы его не запрашивали, просто проигнорируйте письмо: без кода войти нельзя."],
  tr: ["PlainBTC giriş kodunuz: {code}", "Giriş kodunuz", "Portföyünüzü açmak için bu kodu plainbtc.com'da girin. Kod 10 dakika geçerlidir.", "Bu kodu siz istemediyseniz bu e-postayı yok sayın: kod olmadan kimse giriş yapamaz."],
  id: ["Kode masuk PlainBTC Anda: {code}", "Kode masuk Anda", "Masukkan kode ini di plainbtc.com untuk membuka portofolio Anda. Kode berlaku 10 menit.", "Jika Anda tidak memintanya, abaikan email ini: tidak ada yang bisa masuk tanpa kode."],
  ja: ["PlainBTCのログインコード：{code}", "ログインコード", "plainbtc.comでこのコードを入力すると、ポートフォリオを開けます。有効期限は10分です。", "心当たりがない場合は、このメールを無視してください。コードがなければ誰もログインできません。"],
  ko: ["PlainBTC 로그인 코드: {code}", "로그인 코드", "plainbtc.com에서 이 코드를 입력하면 포트폴리오를 열 수 있습니다. 코드는 10분 동안 유효합니다.", "요청하지 않았다면 이 메일을 무시하세요. 코드 없이는 아무도 로그인할 수 없습니다."],
};

export async function sendCode(env, email, code, lang) {
  const [subject, heading, body, ignore] = T[lang] || T.en;
  const html = `<!doctype html><html><body style="margin:0;padding:0;background:#f4efe4;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#f4efe4"><tr><td align="center" style="padding:28px 16px;">
<table role="presentation" width="520" cellpadding="0" cellspacing="0" style="width:100%;max-width:520px;font-family:Georgia,'Times New Roman',serif;color:#0b1630;">
<tr><td style="padding:0 2px 16px;border-bottom:2px solid #0b1630;"><img src="https://plainbtc.com/assets/img/email-logo.png" width="174" height="35" alt="PlainBTC" style="display:block;border:0;"></td></tr>
<tr><td style="padding:22px 0 0;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#fbf8f1" style="background:#fbf8f1;border:1px solid #d9d4ca;border-radius:14px;"><tr><td style="padding:28px;">
<h1 style="margin:0 0 10px;font-size:24px;line-height:1.2;">${heading}</h1>
<p style="margin:0 0 18px;font-size:16px;line-height:1.55;color:#2f3b57;">${body}</p>
<p style="margin:0 0 18px;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:34px;font-weight:700;letter-spacing:0.18em;">${code}</p>
<p style="margin:0;padding-top:14px;border-top:1px solid #d9d4ca;font-size:13px;line-height:1.5;color:#636c82;">${ignore}</p>
</td></tr></table></td></tr></table></td></tr></table></body></html>`;
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.RESEND_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      from: "PlainBTC <news@plainbtc.com>",
      to: [email],
      subject: subject.replace("{code}", code),
      html,
      text: `${heading}\n\n${code}\n\n${body}\n\n${ignore}`,
    }),
  });
  return r.ok;
}
