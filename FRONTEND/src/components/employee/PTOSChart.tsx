import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";

interface PTOSChartProps {
  data: {
    day: string;
    score: number;
  }[];
}

const PTOSChart = ({ data }: PTOSChartProps) => {
  return (
    <div className="border rounded-xl p-5 mt-6">

      <h3 className="text-lg font-bold mb-4">
        Weekly PTOS Performance
      </h3>


      <div className="w-full h-72">

        <ResponsiveContainer width="100%" height="100%">

          <LineChart data={data}>

            <CartesianGrid strokeDasharray="3 3" />

            <XAxis dataKey="day" />

            <YAxis domain={[0, 100]} />

            <Tooltip />

            <Line
              type="monotone"
              dataKey="score"
              stroke="#7e22ce"
              strokeWidth={3}
            />

          </LineChart>

        </ResponsiveContainer>

      </div>

    </div>
  );
};

export default PTOSChart;