//! JSON Lines adapter for the CF-12 suite. No network provider or credentials.
use aeoi_bridge::{
    llm::{self, Msg},
    select,
    tools::{compact_for_model, Bridge, ToolDef},
    SYSTEM_PROMPT,
};
use aeoi_web::{
    design,
    provider::{BoxFut, ChatResponse, MockProvider, Provider},
};
use serde_json::{json, Value};
use std::{
    io::{self, BufRead},
    sync::Mutex,
    time::Duration,
};

struct Script {
    turns: Mutex<Vec<Value>>,
    submit: Option<Value>,
}
impl Provider for Script {
    fn name(&self) -> &str {
        "offline"
    }
    fn model(&self) -> &str {
        "script"
    }
    fn chat<'a>(
        &'a self,
        system: &'a str,
        msgs: &'a [Msg],
        tools: &'a [ToolDef],
    ) -> BoxFut<'a, Result<ChatResponse, String>> {
        let last = match msgs.last() {
            Some(Msg::User { text }) => text.as_str(),
            _ => "",
        };
        let names: Vec<_> = tools.iter().map(|t| &t.name).collect();
        self.turns
            .lock()
            .unwrap()
            .push(json!({"system":system,"last":last,"tools":names}));
        let reply = match self.submit.clone().filter(|_| tools.len() == 1) {
            Some(answer) => MockProvider::calls(vec![(design::SUBMIT, json!({"answer":answer}))]),
            None => MockProvider::calls(vec![(
                "control_lti_poles_zeros",
                json!({"system":{"kind":"tf","num":[1],"den":[1,1],"ts":0}}),
            )]),
        };
        Box::pin(async move { Ok(reply) })
    }
}

async fn observe(b: &Bridge, q: Value) -> Value {
    match q["action"].as_str().unwrap() {
        "catalog" => {
            let g = llm::gemini_request_body(SYSTEM_PROMPT, &[], &b.tools);
            let o = llm::openai_request_body("offline", SYSTEM_PROMPT, &[], &b.tools);
            let losses:Vec<_>=b.tools.iter().map(|t|json!({"name":t.name,"changes":t.losses.iter().map(|l|json!([l.path,l.what])).collect::<Vec<_>>() })).collect();
            json!({"gemini":g["tools"][0]["functionDeclarations"],"openai":o["tools"],"losses":losses,"prompt":SYSTEM_PROMPT})
        }
        "select" => {
            let prior: Vec<String> = serde_json::from_value(q["prior"].clone()).unwrap();
            let mut s = select::select(&b.tools, q["text"].as_str().unwrap(), &prior);
            if let Some(args) = q.get("load") {
                select::load_tools(&b.tools, &mut s, args);
            }
            json!({"selection":s,"tools":select::declared(&b.tools,&s).into_iter().map(|t|t.name).collect::<Vec<_>>()})
        }
        "call" => {
            let host = q
                .get("host")
                .map(|v| Bridge::new().with_method_policy(v.clone()));
            let history: Vec<Msg> = serde_json::from_value(q["history"].clone()).unwrap();
            let (env, _) = host.as_ref().unwrap_or(b).call_grounded(
                q["name"].as_str().unwrap(),
                &q["args"],
                Some(&llm::user_text(&history)),
            );
            json!({"view":compact_for_model(&env,16),"envelope":env})
        }
        "view" => compact_for_model(&q["envelope"], q["limit"].as_u64().unwrap() as usize),
        "budget" => {
            let p = Script {
                turns: Mutex::default(),
                submit: q.get("submit").cloned(),
            };
            let task = design::engdesign_tasks()
                .into_iter()
                .find(|t| t["id"] == "engdesign/ZC_02")
                .unwrap();
            let r = design::run_task(
                &p,
                b,
                &task,
                q["limit"].as_u64().unwrap() as usize,
                Duration::from_secs(10),
                |_| {},
            )
            .await;
            json!({"executed":r.tools.len(),"turns":p.turns.into_inner().unwrap(),"budget_notices":r.budget_notices,"submission":r.submission,"stopped":r.stopped})
        }
        _ => panic!("unknown action"),
    }
}
#[tokio::main(flavor = "current_thread")]
async fn main() {
    let b = Bridge::new();
    for line in io::stdin().lock().lines() {
        let q: Value = serde_json::from_str(&line.unwrap()).unwrap();
        println!("{}", observe(&b, q).await);
    }
}
