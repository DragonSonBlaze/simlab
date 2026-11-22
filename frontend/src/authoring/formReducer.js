import { emptyQuestion, metadataSource } from "./form.js";

// The only place the author form changes. Every edit in the UI dispatches one of these actions.

export const load = (form) => ({ type: "load", form });
export const setField = (field, value) => ({ type: "set_field", field, value }); // simulation, title or statement
export const setGoals = (goals) => ({ type: "set_goals", goals });
export const addQuestion = (answer_type = "choice") => ({ type: "add_question", answer_type });
export const removeQuestion = (uid) => ({ type: "remove_question", uid });
export const moveQuestion = (uid, dir) => ({ type: "move_question", uid, dir }); // dir: -1 up, 1 down
export const updateQuestion = (uid, patch) => ({ type: "update_question", uid, patch });
// uids = the question uids in the order they were sent, so ids land on the right questions
// even if the author added or moved one while the request was running.
// metadata: the response's list, in the same (payload) order as question_ids.
export const saved = (id, question_ids, uids, metadata = []) => ({ type: "saved", id, question_ids, uids, metadata });

// A question has metadata once the server stored a status for it (ok, failed or off).
const hasMetadata = (q) => Boolean(q.metadata?.status);

// An algebra key left empty that the AI wrote on Save: the editor shows it, so the next Save sends it back.
function withServerKey(q) {
  const aiKey = q.metadata?.ai_key;
  if (q.answer_type !== "algebra" || !aiKey || q.algebra.latex.trim()) return q;
  return { ...q, algebra: { ...q.algebra, latex: aiKey, aiKeyConfirmed: false } };
}

export function formReducer(form, action) {
  switch (action.type) {
    case "load":
      return action.form;

    case "set_field":
      return { ...form, [action.field]: action.value };

    case "set_goals":
      return { ...form, learning_goals: action.goals };

    case "add_question":
      return { ...form, questions: [...form.questions, emptyQuestion(action.answer_type)] };

    case "remove_question":
      return { ...form, questions: form.questions.filter((q) => q.uid !== action.uid) };

    case "move_question": {
      const from = form.questions.findIndex((q) => q.uid === action.uid);
      const to = from + action.dir;
      if (from === -1 || to < 0 || to >= form.questions.length) return form;
      const questions = [...form.questions];
      [questions[from], questions[to]] = [questions[to], questions[from]];
      return { ...form, questions };
    }

    // Shallow merge: nested blocks are replaced whole, e.g. { numeric: { ...q.numeric, value } }.
    // An edit to what the AI check depends on marks its metadata stale until the next Save.
    case "update_question":
      return {
        ...form,
        questions: form.questions.map((q) => {
          if (q.uid !== action.uid) return q;
          const next = { ...q, ...action.patch };
          if (hasMetadata(q) && metadataSource(next) !== metadataSource(q)) next.metadataStale = true;
          return next;
        }),
      };

    // After a save, remember the server ids so the next Save is a PUT, never a duplicate create.
    case "saved": {
      const idByUid = {};
      const metadataByUid = {};
      action.uids.forEach((uid, i) => {
        idByUid[uid] = action.question_ids?.[i];
        metadataByUid[uid] = action.metadata?.[i] ?? {};
      });
      return {
        ...form,
        id: action.id,
        questions: form.questions.map((q) =>
          idByUid[q.uid] ? withServerKey({ ...q, id: idByUid[q.uid], metadata: metadataByUid[q.uid], metadataStale: false }) : q
        ),
      };
    }

    default:
      throw new Error(`Unknown form action: ${action.type}`);
  }
}
