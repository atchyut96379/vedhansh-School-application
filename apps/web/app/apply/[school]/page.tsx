import { PublicAdmissions } from "../../admissions";

export default async function ApplyPage({params}: {params: Promise<{school: string}>}) {
  return <PublicAdmissions school={(await params).school}/>;
}
